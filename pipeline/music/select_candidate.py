"""Candidate selection and comparison module for ACE-Step 1.5 music.

Enables human-in-the-loop review, side-by-side comparison, and selection of
the final musical score for assembly into the historical short film.
"""

import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pipeline.music.config import MusicConfig, load_music_config
from pipeline.music.validate_audio import validate_music_audio

logger = logging.getLogger(__name__)


def list_candidates(config: Optional[MusicConfig] = None) -> List[Dict[str, Any]]:
    """List all available generated candidates with their validation stats and metadata."""
    cfg = config or load_music_config()
    candidates: List[Dict[str, Any]] = []

    if not cfg.candidates_dir.exists():
        return candidates

    for cand_dir in sorted(cfg.candidates_dir.iterdir()):
        if not cand_dir.is_dir():
            continue
        cid = cand_dir.name
        audio_files = list(cand_dir.glob("*.wav")) + list(cand_dir.glob("*.mp3"))
        if not audio_files:
            continue

        audio_file = audio_files[0]
        meta_file = audio_file.with_suffix(".json")
        meta: Dict[str, Any] = {}
        if meta_file.exists():
            try:
                with open(meta_file, "r", encoding="utf-8") as jf:
                    meta = json.load(jf)
            except Exception as e:
                logger.warning("Could not load companion metadata: %s", e)

        v_report = validate_music_audio(audio_file)
        candidates.append({
            "candidate_id": cid,
            "file": str(audio_file),
            "is_valid": v_report.is_valid,
            "duration_s": v_report.duration_s,
            "sample_rate": v_report.sample_rate,
            "channels": v_report.channels,
            "sha256": v_report.sha256,
            "seed": meta.get("seed"),
            "prompt": meta.get("prompt"),
            "errors": v_report.errors,
            "warnings": v_report.warnings,
        })

    return candidates


def select_music_candidate(
    candidate_id: str,
    reason: str,
    approved_by: str = "human_director",
    config: Optional[MusicConfig] = None,
) -> Dict[str, Any]:
    """Select a candidate as the official soundtrack for film assembly.

    Copies the candidate audio to assets/music/selected/soundtrack.wav and
    writes detailed selection metadata.

    Args:
        candidate_id: ID of candidate (e.g. 'candidate_01', 'candidate_02').
        reason: Artistic/technical justification for selection.
        approved_by: Identifier of the approving director/curator.
        config: MusicConfig instance.

    Returns:
        Dictionary summarizing the selected candidate and output paths.
    """
    cfg = config or load_music_config()
    cand_dir = cfg.candidates_dir / candidate_id
    if not cand_dir.exists():
        raise FileNotFoundError(f"Candidate directory does not exist: {cand_dir}")

    audio_files = list(cand_dir.glob(f"{candidate_id}.wav")) + list(cand_dir.glob("*.wav"))
    if not audio_files:
        raise FileNotFoundError(f"No WAV audio found for candidate {candidate_id} in {cand_dir}")

    source_audio = audio_files[0]
    validation = validate_music_audio(source_audio)
    if not validation.is_valid:
        raise ValueError(f"Candidate audio is invalid: {validation.errors}")

    # Read companion metadata if available
    comp_json = source_audio.with_suffix(".json")
    companion_meta: Dict[str, Any] = {}
    if comp_json.exists():
        try:
            with open(comp_json, "r", encoding="utf-8") as jf:
                companion_meta = json.load(jf)
        except Exception as e:
            logger.warning("Failed to parse companion json: %s", e)

    cfg.selected_dir.mkdir(parents=True, exist_ok=True)
    dest_audio = cfg.selected_dir / "soundtrack.wav"
    shutil.copy2(source_audio, dest_audio)

    # Write selection info
    info = {
        "selected_candidate": candidate_id,
        "selection_timestamp": datetime.now(timezone.utc).isoformat(),
        "approved_by": approved_by,
        "reason": reason,
        "source_file": str(source_audio),
        "target_file": str(dest_audio),
        "duration_s": validation.duration_s,
        "sample_rate": validation.sample_rate,
        "channels": validation.channels,
        "sha256": validation.sha256,
        "generation_metadata": companion_meta,
    }

    info_path = cfg.selected_dir / "selected_info.json"
    with open(info_path, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)

    # Update runs.jsonl
    runs_log = cfg.music_dir / "runs.jsonl"
    runs_log.parent.mkdir(parents=True, exist_ok=True)
    log_entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": "select_candidate",
        "candidate_id": candidate_id,
        "approved_by": approved_by,
        "reason": reason,
        "duration_s": validation.duration_s,
        "sha256": validation.sha256,
    }
    with open(runs_log, "a", encoding="utf-8") as f:
        f.write(json.dumps(log_entry) + "\n")

    logger.info("Successfully selected %s as official soundtrack.", candidate_id)
    return info
