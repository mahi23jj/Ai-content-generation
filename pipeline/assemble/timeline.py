"""Authoritative timeline construction and media mapping.

Module: pipeline/assemble/timeline.py
"""

from __future__ import annotations

import hashlib
import json
import logging
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pipeline.assemble.config import AssemblyConfig

logger = logging.getLogger("pipeline.assemble.timeline")


def get_sha256(filepath: Path) -> str:
    """Calculate SHA-256 hash of a file."""
    if not filepath.exists():
        return ""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def get_wav_duration(filepath: Path) -> float:
    """Read duration in seconds from a standard WAV file header."""
    if not filepath.exists():
        return 0.0
    with wave.open(str(filepath), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return frames / float(rate) if rate > 0 else 0.0


# Editorial Crop Directives for 9:16 Vertical
# Horizontal 16:9 is native 1024x576 -> scaled 1920x1080 without crop.
CROP_DIRECTIVES_VERTICAL = {
    "shot_01": {
        "mode": "smart_crop",
        "crop_x": 350,
        "crop_y": 0,
        "crop_w": 324,
        "crop_h": 576,
        "description": "Centered crop on rural Ethiopian village path and stone houses.",
    },
    "shot_02": {
        "mode": "smart_crop",
        "crop_x": 260,
        "crop_y": 0,
        "crop_w": 324,
        "crop_h": 576,
        "description": "Center-left crop keeping both father and feverish child on bed in frame.",
    },
    "shot_03": {
        "mode": "smart_crop",
        "crop_x": 350,
        "crop_y": 0,
        "crop_w": 324,
        "crop_h": 576,
        "description": "Centered crop on rural pharmacy wooden counter and pharmacist.",
    },
    "shot_04": {
        "mode": "smart_crop",
        "crop_x": 350,
        "crop_y": 0,
        "crop_w": 324,
        "crop_h": 576,
        "description": "Intimate center crop on father's face disclosing illiteracy.",
    },
    "shot_05": {
        "mode": "blurred_extension",
        "fg_scale": "1080:608",
        "description": "SPECIAL TREATMENT: Blurred-background extension keeping BOTH left hand (rat poison) and right hand (child medicine) visible.",
    },
    "shot_06": {
        "mode": "smart_crop",
        "crop_x": 350,
        "crop_y": 0,
        "crop_w": 324,
        "crop_h": 576,
        "description": "Centered crop on dusty trail walking greeting approach.",
    },
    "shot_07": {
        "mode": "blurred_extension",
        "fg_scale": "1080:608",
        "description": "SPECIAL TREATMENT: Blurred-background extension keeping warm two-handed greeting and accidental medicine switch visible.",
    },
    "shot_08": {
        "mode": "smart_crop",
        "crop_x": 350,
        "crop_y": 0,
        "crop_w": 324,
        "crop_h": 576,
        "description": "Centered crop on bedside medicine administration.",
    },
    "shot_09": {
        "mode": "smart_crop",
        "crop_x": 350,
        "crop_y": 0,
        "crop_w": 324,
        "crop_h": 576,
        "description": "Centered crop on father on low wooden stool in silent grief.",
    },
    "end_card": {
        "mode": "canvas",
        "description": "Dark aesthetic title slate with centered title, literacy message, and AI disclosure.",
    },
}


def build_timeline_manifest(config: Optional[AssemblyConfig] = None) -> Dict[str, Any]:
    """Construct deterministic timeline manifest mapping all storyboard shots to media assets."""
    cfg = config or AssemblyConfig()

    with open(cfg.storyboard_path, "r", encoding="utf-8") as f:
        storyboard = json.load(f)

    shots = storyboard.get("shots", [])
    timeline_entries: List[Dict[str, Any]] = []

    current_timeline_s = 0.0
    pause_s = cfg.inter_scene_pause_s

    # Narrative Shots 01 through 09
    for idx, s in enumerate(shots, 1):
        shot_id = f"shot_{idx:02d}"
        scene_id = f"scene_{idx:02d}"

        # Resolve media files
        video_file = cfg.video_dir / scene_id / f"{shot_id}.mp4"
        narration_file = cfg.narration_dir / f"{scene_id}.wav"
        if not narration_file.exists():
            narration_file = cfg.project_root / "assets" / "audio" / "narration" / f"{scene_id}.wav"

        narr_dur = get_wav_duration(narration_file)
        shot_dur = round(narr_dur + pause_s, 3)

        start_time_s = round(current_timeline_s, 3)
        end_time_s = round(current_timeline_s + shot_dur, 3)
        current_timeline_s = end_time_s

        crop_info = CROP_DIRECTIVES_VERTICAL.get(shot_id, {})

        timeline_entries.append({
            "timeline_order": idx,
            "shot_id": shot_id,
            "scene_id": scene_id,
            "title": s.get("title", f"Shot {idx}"),
            "start_time_s": start_time_s,
            "end_time_s": end_time_s,
            "duration_s": shot_dur,
            "narration_duration_s": round(narr_dur, 3),
            "inter_scene_pause_s": pause_s,
            "narration_file": str(narration_file),
            "narration_sha256": get_sha256(narration_file),
            "video_file": str(video_file),
            "video_sha256": get_sha256(video_file),
            "narration_text": s.get("narration", ""),
            "subtitles_en": s.get("subtitles_en", []),
            "crop_vertical": crop_info,
        })

    # End Card entry
    end_card_data = storyboard.get("end_card", {})
    end_card_dur = cfg.end_card_duration_s
    end_card_start = round(current_timeline_s, 3)
    end_card_end = round(current_timeline_s + end_card_dur, 3)
    current_timeline_s = end_card_end

    timeline_entries.append({
        "timeline_order": len(shots) + 1,
        "shot_id": "end_card",
        "scene_id": "end_card",
        "title": "Closing End Card",
        "start_time_s": end_card_start,
        "end_time_s": end_card_end,
        "duration_s": round(end_card_dur, 3),
        "narration_duration_s": 0.0,
        "inter_scene_pause_s": 0.0,
        "narration_file": None,
        "narration_sha256": None,
        "video_file": None,
        "video_sha256": None,
        "text_amharic": end_card_data.get("text_amharic", "መሠረተ ትምህርት — ማንበብና መጻፍ ለሕይወት።"),
        "text_english": end_card_data.get("text_english", "Meserete Timihirt — Reading and writing for life."),
        "ai_disclosure": end_card_data.get("ai_disclosure", "Made with AI"),
        "crop_vertical": CROP_DIRECTIVES_VERTICAL.get("end_card", {}),
    })

    total_film_duration = round(current_timeline_s, 3)
    is_duration_valid = 60.0 <= total_film_duration <= 90.0

    manifest = {
        "project": "The Two Medicines (ሁለቱ መድኃኒቶች)",
        "pipeline_version": "v2.0-final",
        "total_film_duration_s": total_film_duration,
        "target_planned_s": storyboard.get("project", {}).get("target_duration_s", 81),
        "is_duration_valid": is_duration_valid,
        "shot_count": len(shots),
        "total_timeline_entries": len(timeline_entries),
        "music_path": str(cfg.music_path),
        "music_sha256": get_sha256(cfg.music_path),
        "subtitles_path": str(cfg.subtitles_srt),
        "subtitles_sha256": get_sha256(cfg.subtitles_srt),
        "timeline": timeline_entries,
    }

    return manifest
