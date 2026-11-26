"""Importer for downloaded Kaggle ACE-Step 1.5 music results.

Unpacks candidate audio from Kaggle output archive, validates WAV headers,
duration, and stream integrity, then stages into assets/music/candidates/.
"""

import json
import logging
import os
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pipeline.music.config import MusicConfig, load_music_config
from pipeline.music.validate_audio import validate_music_audio

logger = logging.getLogger(__name__)


def import_music_results(
    archive_path: Optional[str] = None,
    output_dir: Optional[str] = None,
    manifest_path: Optional[str] = None,
    config: Optional[MusicConfig] = None,
) -> Dict[str, Any]:
    """Import and validate ACE-Step music candidates from Kaggle output archive.

    Args:
        archive_path: Path to music_results.zip. Defaults to config download location.
        output_dir: Destination base directory (defaults to assets/music/candidates).
        manifest_path: Optional path to job manifest.json for parameter cross-validation.
        config: MusicConfig instance.

    Returns:
        Summary dict containing status, list of imported candidates, and validation details.
    """
    cfg = config or load_music_config()
    source_zip = Path(archive_path) if archive_path else cfg.downloads_dir / "music_results.zip"

    if not source_zip.exists():
        # Fallback check for alternate archive names (e.g. Kaggle download naming)
        alt_zips = list(cfg.downloads_dir.glob("*.zip"))
        if alt_zips:
            source_zip = alt_zips[0]
            logger.info("Using archive found at %s", source_zip)
        else:
            raise FileNotFoundError(f"Music archive not found at {source_zip}")

    dest_base = Path(output_dir) if output_dir else cfg.candidates_dir
    dest_base.mkdir(parents=True, exist_ok=True)

    imported_candidates: List[Dict[str, Any]] = []
    errors: List[str] = []

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        with zipfile.ZipFile(source_zip, "r") as zf:
            zf.extractall(temp_path)

        # Look for candidates either at root or inside candidates/ subfolder
        candidate_files = list(temp_path.glob("**/candidate_*.wav")) + list(temp_path.glob("**/candidate_*.mp3"))
        if not candidate_files:
            # Check for any audio files if candidate prefix wasn't used
            candidate_files = list(temp_path.glob("**/*.wav")) + list(temp_path.glob("**/*.mp3"))

        if not candidate_files:
            raise ValueError(f"No audio files found inside archive {source_zip}")

        # Sort candidate files deterministically
        candidate_files = sorted(candidate_files, key=lambda p: p.name)

        min_dur = cfg.validation.min_duration_s
        max_dur = cfg.validation.max_duration_s

        for fpath in candidate_files:
            cid = fpath.stem  # e.g., candidate_01
            target_sub = dest_base / cid
            target_sub.mkdir(parents=True, exist_ok=True)
            target_file = target_sub / fpath.name

            # Copy file
            shutil.copy2(fpath, target_file)

            # Check for companion metadata json
            comp_json = fpath.with_suffix(".json")
            meta_data: Dict[str, Any] = {}
            if comp_json.exists():
                try:
                    with open(comp_json, "r", encoding="utf-8") as jf:
                        meta_data = json.load(jf)
                    shutil.copy2(comp_json, target_sub / comp_json.name)
                except Exception as e:
                    logger.warning("Could not copy companion json %s: %s", comp_json, e)

            # Validate audio
            v_report = validate_music_audio(
                target_file,
                min_duration_s=min_dur,
                max_duration_s=max_dur,
            )

            record = {
                "candidate_id": cid,
                "file": str(target_file),
                "is_valid": v_report.is_valid,
                "duration_s": v_report.duration_s,
                "sample_rate": v_report.sample_rate,
                "channels": v_report.channels,
                "sha256": v_report.sha256,
                "errors": v_report.errors,
                "warnings": v_report.warnings,
                "metadata": meta_data,
            }
            imported_candidates.append(record)
            if not v_report.is_valid:
                errors.append(f"{cid} validation failed: {v_report.errors}")

    # Log to runs.jsonl
    runs_log = cfg.music_dir / "runs.jsonl"
    runs_log.parent.mkdir(parents=True, exist_ok=True)
    log_entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": "import",
        "archive": str(source_zip),
        "candidates_count": len(imported_candidates),
        "valid_count": sum(1 for c in imported_candidates if c["is_valid"]),
        "candidates": [c["candidate_id"] for c in imported_candidates],
    }
    with open(runs_log, "a", encoding="utf-8") as f:
        f.write(json.dumps(log_entry) + "\n")

    return {
        "status": "success" if not errors else "partial_success",
        "archive_path": str(source_zip),
        "imported": imported_candidates,
        "errors": errors,
    }
