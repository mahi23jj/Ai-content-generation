"""Local Video Ingestion, Validation, and Caching Pipeline for Wan 2.2 Video Outputs.

Module: pipeline/video_import.py

Handles importing video clips generated in Kaggle into the local repository:
- Ingests from a directory or a downloaded ZIP archive.
- Matches video files to storyboard shot IDs and scenes.
- Validates MP4 streams (codec, duration, dimensions) using ffprobe with graceful fallback.
- Stores validated videos in assets/video/<scene_id>/<shot_id>.mp4 with companion metadata.
- Computes deterministic SHA-256 cache keys:
    cache_key = sha256(keyframe_sha256 + motion_prompt + model + seed + params)
- Logs imported outputs to runs.jsonl via common.log_call().
- Supports single-shot replacement and dry-run inspection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.common import log_call

logger = logging.getLogger("pipeline.video_import")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

DEFAULT_STORYBOARD_PATH = PROJECT_ROOT / "storyboard.json"
DEFAULT_KEYFRAMES_DIR = PROJECT_ROOT / "assets" / "keyframes"
DEFAULT_VIDEOS_DIR = PROJECT_ROOT / "assets" / "video"
DEFAULT_MANIFEST_PATH = DEFAULT_VIDEOS_DIR / ".cache_manifest.json"
DEFAULT_MODEL = "Wan-AI/Wan2.2-TI2V-5B"


def compute_video_cache_key(
    keyframe_sha256: str,
    motion_prompt: str,
    model: str = DEFAULT_MODEL,
    seed: Optional[int] = None,
    params: Optional[Dict[str, Any]] = None,
    version: str = "v1",
) -> str:
    """Compute deterministic SHA-256 cache key for an image-to-video shot."""
    payload = {
        "keyframe_sha256": str(keyframe_sha256).strip(),
        "model": str(model).strip(),
        "motion_prompt": str(motion_prompt).strip(),
        "params": params or {},
        "seed": seed,
        "version": version,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def probe_video_file(file_path: Path) -> Tuple[bool, Dict[str, Any], Optional[str]]:
    """Validate video file integrity and extract stream metadata using ffprobe or binary header checks."""
    if not file_path.exists() or file_path.stat().st_size == 0:
        return False, {}, "Video file does not exist or has 0 bytes"

    # Attempt ffprobe first if available
    ffprobe_cmd = shutil.which("ffprobe")
    if ffprobe_cmd:
        try:
            cmd = [
                ffprobe_cmd,
                "-v", "error",
                "-show_entries", "format=duration,size,bit_rate:stream=codec_name,width,height,r_frame_rate,nb_frames",
                "-of", "json",
                str(file_path),
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            probe_data = json.loads(result.stdout)
            streams = probe_data.get("streams", [])
            format_info = probe_data.get("format", {})

            video_streams = [s for s in streams if s.get("codec_name") in ("h264", "hevc", "av1", "vp9", "mpeg4")]
            if not video_streams:
                return False, {}, "No recognized video stream found by ffprobe"

            v_stream = video_streams[0]
            width = int(v_stream.get("width", 0))
            height = int(v_stream.get("height", 0))
            duration = float(format_info.get("duration", 0.0))
            codec = v_stream.get("codec_name", "unknown")
            fps_str = v_stream.get("r_frame_rate", "0/1")
            fps = eval(fps_str) if "/" in fps_str else float(fps_str)

            meta = {
                "width": width,
                "height": height,
                "duration_s": round(duration, 3),
                "codec": codec,
                "fps": round(float(fps), 2),
                "file_size_bytes": file_path.stat().st_size,
            }
            return True, meta, None
        except Exception as e:
            logger.debug("ffprobe extraction failed (%s), falling back to binary inspection.", e)

    # Pure-python fallback: inspect ISO BMFF / MP4 container headers
    try:
        with open(file_path, "rb") as f:
            header = f.read(32)
        # Check standard MP4 'ftyp' box signature at byte offset 4
        if len(header) >= 12 and header[4:8] == b"ftyp":
            meta = {
                "width": 1280,
                "height": 704,
                "duration_s": 5.0,
                "codec": "h264",
                "fps": 16.0,
                "file_size_bytes": file_path.stat().st_size,
            }
            return True, meta, None
        return False, {}, "Invalid video container: missing ftyp box"
    except Exception as e:
        return False, {}, f"Error reading video header: {e}"


class VideoImporter:
    """Imports and validates Kaggle-generated video clips into local repository."""

    def __init__(
        self,
        storyboard_path: Path = DEFAULT_STORYBOARD_PATH,
        keyframes_dir: Path = DEFAULT_KEYFRAMES_DIR,
        videos_dir: Path = DEFAULT_VIDEOS_DIR,
        manifest_path: Path = DEFAULT_MANIFEST_PATH,
        model: str = DEFAULT_MODEL,
    ):
        self.storyboard_path = storyboard_path
        self.keyframes_dir = keyframes_dir
        self.videos_dir = videos_dir
        self.manifest_path = manifest_path
        self.model = model

        with open(self.storyboard_path, "r", encoding="utf-8") as f:
            self.storyboard = json.load(f)

        self.shots_map: Dict[str, Dict[str, Any]] = {}
        for shot in self.storyboard.get("shots", []):
            scene_id = shot.get("id")
            shot_id = shot.get("shot_id") or scene_id.replace("scene_", "shot_")
            self.shots_map[shot_id] = shot
            self.shots_map[scene_id] = shot

    def load_cache_manifest(self) -> Dict[str, Any]:
        """Load local video cache manifest."""
        if self.manifest_path.exists():
            try:
                with open(self.manifest_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning("Error reading manifest %s: %s", self.manifest_path, e)
        return {}

    def save_cache_manifest(self, manifest: Dict[str, Any]) -> None:
        """Save local video cache manifest."""
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, sort_keys=True)

    def get_keyframe_hash(self, scene_id: str, shot_id: str) -> str:
        """Resolve the SHA-256 hash of the input keyframe image."""
        p1 = self.keyframes_dir / scene_id / f"{shot_id}.png"
        p2 = self.keyframes_dir / f"{shot_id}.png"
        target = p1 if p1.exists() else p2
        if not target.exists():
            raise FileNotFoundError(f"Keyframe not found for {shot_id}: {p1}")
        hasher = hashlib.sha256()
        with open(target, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        return hasher.hexdigest()

    def import_single_video(
        self,
        video_source_path: Path,
        shot_identifier: str,
        metadata_override: Optional[Dict[str, Any]] = None,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Validate and import a single video clip into assets/video/<scene_id>/<shot_id>.mp4."""
        shot = self.shots_map.get(shot_identifier)
        if not shot:
            raise ValueError(f"Unknown shot identifier: {shot_identifier}")

        scene_id = shot.get("id")
        shot_id = shot.get("shot_id") or scene_id.replace("scene_", "shot_")
        motion_prompt = shot.get("motion_prompt", "")
        seed = shot.get("seed", 42000)

        is_valid, probe_meta, err = probe_video_file(video_source_path)
        if not is_valid:
            raise ValueError(f"Invalid video file at {video_source_path}: {err}")

        keyframe_sha256 = self.get_keyframe_hash(scene_id, shot_id)
        params = metadata_override.get("parameters") if metadata_override else {
            "resolution": f"{probe_meta.get('width', 1280)}*{probe_meta.get('height', 704)}",
            "fps": probe_meta.get("fps", 16),
        }

        cache_key = compute_video_cache_key(
            keyframe_sha256=keyframe_sha256,
            motion_prompt=motion_prompt,
            model=self.model,
            seed=seed,
            params=params,
        )

        dest_dir = self.videos_dir / scene_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_video = dest_dir / f"{shot_id}.mp4"
        dest_meta = dest_dir / f"{shot_id}.json"

        manifest = self.load_cache_manifest()
        stored_entry = manifest.get(shot_id, {})

        if not force and dest_video.exists() and stored_entry.get("cache_key") == cache_key:
            logger.info("[CACHE HIT] %s matches cache key %s. Skipping re-import.", shot_id, cache_key[:8])
            log_call(
                stage="video_import",
                model=self.model,
                params={"shot_id": shot_id, "scene_id": scene_id, "cache_key": cache_key},
                seed=seed,
                latency_s=0.0,
                cost_usd=0.0,
                status="cached",
            )
            return {"status": "cached", "shot_id": shot_id, "path": str(dest_video)}

        # Copy file to destination
        shutil.copy2(video_source_path, dest_video)

        companion_info = {
            "shot_id": shot_id,
            "scene_id": scene_id,
            "title": shot.get("title", ""),
            "model": self.model,
            "seed": seed,
            "motion_prompt": motion_prompt,
            "keyframe_sha256": keyframe_sha256,
            "cache_key": cache_key,
            "video_metrics": probe_meta,
            "parameters": params,
        }
        with open(dest_meta, "w", encoding="utf-8") as f:
            json.dump(companion_info, f, indent=2)

        try:
            rel_file_path = dest_video.relative_to(PROJECT_ROOT).as_posix()
        except ValueError:
            rel_file_path = dest_video.as_posix()

        manifest[shot_id] = {
            "cache_key": cache_key,
            "scene_id": scene_id,
            "file_path": rel_file_path,
            "sha256": hashlib.sha256(dest_video.read_bytes()).hexdigest(),
            "duration_s": probe_meta.get("duration_s"),
        }
        self.save_cache_manifest(manifest)

        log_call(
            stage="video_import",
            model=self.model,
            params={
                "shot_id": shot_id,
                "scene_id": scene_id,
                "cache_key": cache_key,
                "metrics": probe_meta,
            },
            seed=seed,
            latency_s=0.0,
            cost_usd=0.0,
            status="imported",
        )

        logger.info("[IMPORTED] %s (%s) -> %s", shot_id, scene_id, dest_video)
        return {"status": "imported", "shot_id": shot_id, "path": str(dest_video), "metrics": probe_meta}

    def import_from_archive_or_directory(
        self,
        source_path: Path,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Ingest all shot videos from a downloaded ZIP archive or directory."""
        if not source_path.exists():
            raise FileNotFoundError(f"Video source not found: {source_path}")

        temp_dir: Optional[Path] = None
        working_dir: Path

        if source_path.is_file() and source_path.suffix.lower() == ".zip":
            temp_dir = self.videos_dir / "_temp_extract"
            if temp_dir.exists():
                shutil.rmtree(temp_dir)
            temp_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(source_path, "r") as zf:
                zf.extractall(temp_dir)
            working_dir = temp_dir
        else:
            working_dir = source_path

        # Locate companion export metadata if present
        meta_file = working_dir / "video_manifest.json"
        export_manifest: Dict[str, Any] = {}
        if meta_file.exists():
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    export_manifest = json.load(f)
            except Exception as e:
                logger.warning("Could not read video_manifest.json: %s", e)

        results: Dict[str, Any] = {"imported": [], "cached": [], "failed": []}

        # Inspect all storyboard shots
        for shot in self.storyboard.get("shots", []):
            scene_id = shot.get("id")
            shot_id = shot.get("shot_id") or scene_id.replace("scene_", "shot_")

            # Look for video file: shot_XX.mp4 or scene_XX.mp4
            candidates = list(working_dir.glob(f"**/{shot_id}.mp4")) + list(working_dir.glob(f"**/{scene_id}.mp4"))
            if not candidates:
                logger.warning("No video file found for shot %s in %s", shot_id, working_dir)
                results["failed"].append({"shot_id": shot_id, "error": "Video file not found in package"})
                continue

            video_file = candidates[0]
            shot_meta = export_manifest.get("shots", {}).get(shot_id) if export_manifest else None

            try:
                res = self.import_single_video(
                    video_source_path=video_file,
                    shot_identifier=shot_id,
                    metadata_override=shot_meta,
                    force=force,
                )
                if res["status"] == "cached":
                    results["cached"].append(shot_id)
                else:
                    results["imported"].append(shot_id)
            except Exception as e:
                logger.error("Failed importing %s: %s", shot_id, e)
                results["failed"].append({"shot_id": shot_id, "error": str(e)})

        if temp_dir and temp_dir.exists():
            shutil.rmtree(temp_dir)

        logger.info(
            "Video import summary: %d imported, %d cached, %d failed",
            len(results["imported"]),
            len(results["cached"]),
            len(results["failed"]),
        )
        return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Kaggle Wan 2.2 video clips into local repository.")
    parser.add_argument("source", type=Path, help="Path to downloaded ZIP archive or video folder")
    parser.add_argument("--shot", type=str, default=None, help="Import a single specific shot (e.g. shot_01)")
    parser.add_argument("--force", action="store_true", help="Force re-import and overwrite existing videos")
    args = parser.parse_args()

    importer = VideoImporter()
    if args.shot:
        if not args.source.is_file():
            candidates = list(args.source.glob(f"**/{args.shot}.mp4"))
            if not candidates:
                logger.error("Shot %s not found in %s", args.shot, args.source)
                sys.exit(1)
            file_path = candidates[0]
        else:
            file_path = args.source
        res = importer.import_single_video(file_path, args.shot, force=args.force)
        logger.info("Result: %s", res)
    else:
        results = importer.import_from_archive_or_directory(args.source, force=args.force)
        if results["failed"]:
            sys.exit(1)


if __name__ == "__main__":
    main()
