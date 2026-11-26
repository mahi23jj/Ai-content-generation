"""Colab Bundle Packaging and Local Output Importer.

Module: pipeline/video/colab_bundle.py

Provides:
1. `export_colab_bundle()`: Packages storyboard keyframes, prompts, and reproducible manifest into a zip for manual Colab upload.
2. `import_colab_outputs()`: Ingests downloaded `colab_output.zip`, verifies MP4 streams with ffprobe, preserves metadata, and updates `assets/video/`.
3. Secret-safe operation (zero tokens/keys included in bundle).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.common import log_call
from pipeline.video.generator_base import compute_deterministic_video_cache_key
from pipeline.video_import import VideoImporter

logger = logging.getLogger("pipeline.video.colab_bundle")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def export_colab_bundle(
    storyboard_path: Path = PROJECT_ROOT / "storyboard.json",
    keyframes_dir: Path = PROJECT_ROOT / "assets" / "keyframes",
    output_dir: Path = PROJECT_ROOT / "outputs" / "colab_bundle",
    zip_output_path: Path = PROJECT_ROOT / "outputs" / "colab_input.zip",
    shots_filter: Optional[List[str]] = None,
    target_model: str = "stabilityai/stable-video-diffusion-img2vid-xt",
) -> Path:
    """Prepare and package inputs for Google Colab."""
    output_dir.mkdir(parents=True, exist_ok=True)
    kf_dest_dir = output_dir / "keyframes"
    prompts_dest_dir = output_dir / "prompts"
    kf_dest_dir.mkdir(parents=True, exist_ok=True)
    prompts_dest_dir.mkdir(parents=True, exist_ok=True)

    with open(storyboard_path, "r", encoding="utf-8") as f:
        sb = json.load(f)

    shots = sb.get("shots", [])
    manifest_shots = []
    motion_prompts_map = {}

    for s in shots:
        sid = s.get("id")
        shot_id = s.get("shot_id") or sid.replace("scene_", "shot_")

        if shots_filter and shot_id not in shots_filter and sid not in shots_filter:
            continue

        # Locate keyframe image
        p1 = keyframes_dir / sid / f"{shot_id}.png"
        p2 = keyframes_dir / f"{shot_id}.png"
        src_kf = p1 if p1.exists() else (p2 if p2.exists() else None)

        if not src_kf:
            raise FileNotFoundError(f"Keyframe image missing for shot {shot_id}: checked {p1} and {p2}")

        kf_hash = sha256_file(src_kf)
        dest_kf = kf_dest_dir / f"{shot_id}.png"
        shutil.copy2(src_kf, dest_kf)

        motion_prompt = s.get("motion_prompt", "")
        motion_prompts_map[shot_id] = {
            "scene_id": sid,
            "motion_prompt": motion_prompt,
            "visual_description": s.get("image_prompt", ""),
            "target_duration_s": s.get("target_duration_s", s.get("duration_s", 5.0)),
        }

        manifest_shots.append({
            "shot_id": shot_id,
            "scene_id": sid,
            "keyframe_filename": dest_kf.name,
            "keyframe_sha256": kf_hash,
            "target_duration_s": s.get("target_duration_s", s.get("duration_s", 5.0)),
            "motion_prompt": motion_prompt,
            "seed": s.get("seed", 42000 + int(shot_id.split("_")[-1]) if "_" in shot_id else 42001),
        })

    # Write prompts/motion_prompts.json
    prompts_file = prompts_dest_dir / "motion_prompts.json"
    with open(prompts_file, "w", encoding="utf-8") as f:
        json.dump(motion_prompts_map, f, indent=2, ensure_ascii=False)

    # Write manifest.json
    manifest = {
        "project": sb.get("project", {}).get("title_amharic", "ሁለቱ መድኃኒቶች"),
        "target_model": target_model,
        "total_shots": len(manifest_shots),
        "shots": manifest_shots,
        "packaging_timestamp": os.environ.get("COLAB_BUNDLE_TIMESTAMP", "reproducible_timestamp"),
    }
    manifest_path = output_dir / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    # Package into ZIP archive
    zip_output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_output_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(output_dir):
            for file in files:
                abs_f = Path(root) / file
                rel_f = abs_f.relative_to(output_dir)
                z.write(abs_f, arcname=str(rel_f))

    logger.info("Successfully exported Colab bundle to %s (%d shots)", zip_output_path, len(manifest_shots))
    return zip_output_path


def import_colab_outputs(
    archive_or_dir: Path,
    videos_dest_dir: Path = PROJECT_ROOT / "assets" / "video",
    storyboard_path: Path = PROJECT_ROOT / "storyboard.json",
    force: bool = False,
) -> Dict[str, Any]:
    """Import and validate generated videos from Colab output archive or directory."""
    importer = VideoImporter(
        storyboard_path=storyboard_path,
        keyframes_dir=PROJECT_ROOT / "assets" / "keyframes",
        videos_dir=videos_dest_dir,
        manifest_path=videos_dest_dir / ".cache_manifest.json",
    )
    return importer.import_from_archive_or_directory(archive_or_dir, force=force)
