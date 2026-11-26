"""Keyframe and Manifest Bundle Exporter for Kaggle Wan 2.2 Video Generation.

Module: pipeline/export_kaggle_bundle.py

Packages the approved keyframes and motion prompts from storyboard.json into a
clean, self-contained directory and ZIP archive for upload as a private Kaggle Dataset.

Guarantees:
- Never includes secrets, API keys, or unrelated repository files.
- Validates that each expected keyframe exists and is non-empty before packaging.
- Generates a canonical `keyframes_manifest.json` matching storyboard shot IDs and motion prompts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

logger = logging.getLogger("pipeline.export_kaggle_bundle")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

DEFAULT_STORYBOARD_PATH = PROJECT_ROOT / "storyboard.json"
DEFAULT_KEYFRAMES_DIR = PROJECT_ROOT / "assets" / "keyframes"
DEFAULT_BUNDLE_DIR = PROJECT_ROOT / "assets" / "kaggle_bundle"
DEFAULT_ZIP_PATH = PROJECT_ROOT / "outputs" / "kaggle_keyframes_bundle.zip"


def compute_file_sha256(file_path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def build_bundle_manifest(
    storyboard_path: Path = DEFAULT_STORYBOARD_PATH,
    keyframes_dir: Path = DEFAULT_KEYFRAMES_DIR,
) -> Dict[str, Any]:
    """Inspect storyboard shots and build the canonical Kaggle input manifest."""
    if not storyboard_path.exists():
        raise FileNotFoundError(f"Storyboard not found: {storyboard_path}")

    with open(storyboard_path, "r", encoding="utf-8") as f:
        storyboard = json.load(f)

    shots = storyboard.get("shots", [])
    if not shots:
        raise ValueError("Storyboard contains no shots.")

    manifest_shots: List[Dict[str, Any]] = []

    for shot in shots:
        scene_id = shot.get("id")
        shot_id = shot.get("shot_id") or scene_id.replace("scene_", "shot_")
        duration_s = shot.get("duration_s", 8)
        seed = shot.get("seed", 42000)
        motion_prompt = shot.get("motion_prompt", "").strip()

        # Locate keyframe image
        keyframe_path = keyframes_dir / scene_id / f"{shot_id}.png"
        alt_keyframe_path = keyframes_dir / f"{shot_id}.png"

        actual_path = None
        if keyframe_path.exists() and keyframe_path.stat().st_size > 0:
            actual_path = keyframe_path
        elif alt_keyframe_path.exists() and alt_keyframe_path.stat().st_size > 0:
            actual_path = alt_keyframe_path

        if not actual_path:
            raise FileNotFoundError(
                f"Missing keyframe for {shot_id} ({scene_id}). Expected at {keyframe_path}"
            )

        keyframe_sha256 = compute_file_sha256(actual_path)

        manifest_shots.append({
            "shot_id": shot_id,
            "scene_id": scene_id,
            "title": shot.get("title", ""),
            "duration_s": duration_s,
            "seed": seed,
            "motion_prompt": motion_prompt,
            "image_filename": f"{shot_id}.png",
            "source_path": actual_path.relative_to(PROJECT_ROOT).as_posix(),
            "keyframe_sha256": keyframe_sha256,
            "recommended_frames": 81,  # Standard Wan 2.2 frame count (~3.4s @ 24fps, ~5s @ 16fps)
            "recommended_fps": 16,
            "recommended_resolution": "1280*704",
        })

    manifest = {
        "project_title": storyboard.get("project", {}).get("english_title", "The Two Medicines"),
        "model_target": "Wan-AI/Wan2.2-TI2V-5B",
        "total_shots": len(manifest_shots),
        "shots": manifest_shots,
    }

    return manifest


def export_kaggle_bundle(
    storyboard_path: Path = DEFAULT_STORYBOARD_PATH,
    keyframes_dir: Path = DEFAULT_KEYFRAMES_DIR,
    output_dir: Path = DEFAULT_BUNDLE_DIR,
    zip_output_path: Path = DEFAULT_ZIP_PATH,
) -> Path:
    """Package keyframes and manifest into bundle folder and ZIP archive."""
    manifest = build_bundle_manifest(storyboard_path, keyframes_dir)

    output_dir.mkdir(parents=True, exist_ok=True)
    images_dir = output_dir / "keyframes"
    images_dir.mkdir(parents=True, exist_ok=True)

    # Copy keyframes into flat directory structure for easy Kaggle access
    for shot_info in manifest["shots"]:
        src_path = PROJECT_ROOT / shot_info["source_path"]
        dest_path = images_dir / shot_info["image_filename"]
        shutil.copy2(src_path, dest_path)
        logger.info("Bundled keyframe %s -> %s", src_path.name, dest_path)

    # Save manifest inside bundle
    manifest_file = output_dir / "keyframes_manifest.json"
    with open(manifest_file, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    logger.info("Saved bundle manifest: %s", manifest_file)

    # Create ZIP archive
    zip_output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(manifest_file, arcname="keyframes_manifest.json")
        for img_file in images_dir.glob("*.png"):
            zf.write(img_file, arcname=f"keyframes/{img_file.name}")

    logger.info("Created Kaggle Dataset ZIP archive: %s (%d bytes)", zip_output_path, zip_output_path.stat().st_size)
    return zip_output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export keyframe bundle and manifest for Kaggle video generation.")
    parser.add_argument("--storyboard", type=Path, default=DEFAULT_STORYBOARD_PATH, help="Path to storyboard.json")
    parser.add_argument("--keyframes-dir", type=Path, default=DEFAULT_KEYFRAMES_DIR, help="Path to keyframes directory")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_BUNDLE_DIR, help="Output bundle directory")
    parser.add_argument("--zip-output", type=Path, default=DEFAULT_ZIP_PATH, help="Output ZIP path")
    args = parser.parse_args()

    export_kaggle_bundle(
        storyboard_path=args.storyboard,
        keyframes_dir=args.keyframes_dir,
        output_dir=args.output_dir,
        zip_output_path=args.zip_output,
    )


if __name__ == "__main__":
    main()
