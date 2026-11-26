"""Subtitle Generation Module for 'The Two Medicines'.

Extracts English subtitle cues from storyboard.json (`subtitles_en`) and exports
synchronized SRT and WebVTT subtitle files using actual audio durations per shot,
split proportionally by character count when a shot has multiple cues.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import wave
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.common import log_call
from pipeline.validate import validate_or_exit

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


@dataclass
class SubtitleCue:
    """Represents a single timed subtitle block."""
    index: int
    scene_id: str
    start_seconds: float
    end_seconds: float
    text: str
    duration_source: str  # "actual_audio" or "planned_storyboard"


def get_audio_duration_seconds(audio_path: Path) -> Optional[float]:
    """Inspect WAV audio file and return its duration in seconds."""
    if not audio_path.exists() or audio_path.stat().st_size == 0:
        return None
    try:
        with wave.open(str(audio_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return round(frames / float(rate), 3)
    except Exception as e:
        logger.warning("Could not read WAV duration from %s: %s", audio_path, e)
    return None


def format_srt_timestamp(seconds: float) -> str:
    """Format float seconds to SRT timestamp: HH:MM:SS,mmm."""
    total_ms = int(round(seconds * 1000))
    hours = total_ms // 3600000
    minutes = (total_ms % 3600000) // 60000
    secs = (total_ms % 60000) // 1000
    millis = total_ms % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def format_vtt_timestamp(seconds: float) -> str:
    """Format float seconds to WebVTT timestamp: HH:MM:SS.mmm."""
    total_ms = int(round(seconds * 1000))
    hours = total_ms // 3600000
    minutes = (total_ms % 3600000) // 60000
    secs = (total_ms % 60000) // 1000
    millis = total_ms % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def calculate_subtitle_timings(
    storyboard: Dict[str, Any],
    audio_dir: Optional[Path] = None,
    use_planned_only: bool = False,
    include_end_card: bool = True,
    pause_between_seconds: float = 0.4,
) -> Tuple[List[SubtitleCue], List[str]]:
    """Calculate non-overlapping cumulative timings for storyboard scenes.

    When a shot contains multiple cues in `subtitles_en`, the shot's duration
    is distributed proportionally based on character count.

    Returns:
        Tuple of (cues_list, timing_notes_list).
    """
    cues: List[SubtitleCue] = []
    timing_notes: List[str] = []
    current_time = 0.0
    cue_idx = 1

    shots = storyboard.get("shots", [])
    if not isinstance(shots, list) or len(shots) == 0:
        raise ValueError("Storyboard contains no shots for subtitle generation.")

    for idx, shot in enumerate(shots, start=1):
        scene_id = shot.get("id", f"scene_{idx:02d}")
        planned_duration = float(shot.get("duration_s", 0.0))

        # Extract cue list from subtitles_en
        raw_cues = shot.get("subtitles_en", [])
        if isinstance(raw_cues, str):
            cues_for_shot = [raw_cues]
        elif isinstance(raw_cues, list):
            cues_for_shot = [str(c).strip() for c in raw_cues if str(c).strip()]
        else:
            cues_for_shot = []

        if not cues_for_shot:
            logger.warning("Shot %s has empty 'subtitles_en' list.", scene_id)
            cues_for_shot = [""]

        # Determine actual audio duration
        actual_duration: Optional[float] = None
        duration_source = "planned_storyboard"

        if not use_planned_only and audio_dir:
            candidates = [
                audio_dir / f"{scene_id}.wav",
                audio_dir / f"scene_{idx:02d}.wav",
            ]
            for cand in candidates:
                dur = get_audio_duration_seconds(cand)
                if dur is not None and dur > 0:
                    actual_duration = dur
                    duration_source = "actual_audio"
                    break

        duration_used = actual_duration if actual_duration is not None else planned_duration

        if actual_duration is not None and planned_duration > 0:
            delta = actual_duration - planned_duration
            note = (
                f"Scene {scene_id}: planned={planned_duration:.2f}s, "
                f"actual={actual_duration:.2f}s (delta={delta:+.2f}s, cues={len(cues_for_shot)})"
            )
            timing_notes.append(note)
            logger.info("[TIMING] %s", note)
        else:
            timing_notes.append(f"Scene {scene_id}: using planned={planned_duration:.2f}s (no audio)")

        # Distribute duration_used proportionally across cues by non-whitespace character length
        char_counts = [max(1, len(re_sub(c))) for c in cues_for_shot]
        total_chars = sum(char_counts)

        shot_start = current_time
        shot_accum = 0.0

        for i, cue_text in enumerate(cues_for_shot):
            prop = char_counts[i] / float(total_chars)
            cue_dur = round(duration_used * prop, 3)
            # Ensure last cue cleanly absorbs any rounding discrepancy
            if i == len(cues_for_shot) - 1:
                cue_dur = round(duration_used - shot_accum, 3)

            start_t = round(shot_start + shot_accum, 3)
            end_t = round(start_t + cue_dur, 3)
            shot_accum += cue_dur

            cues.append(
                SubtitleCue(
                    index=cue_idx,
                    scene_id=scene_id,
                    start_seconds=start_t,
                    end_seconds=end_t,
                    text=cue_text,
                    duration_source=duration_source,
                )
            )
            cue_idx += 1

        if duration_source == "actual_audio":
            current_time = shot_start + duration_used + pause_between_seconds
        else:
            current_time = shot_start + duration_used

    # Handle end_card if present
    end_card = storyboard.get("end_card")
    if include_end_card and isinstance(end_card, dict):
        raw_end_cues = end_card.get("subtitles_en")
        if not raw_end_cues:
            end_text = (end_card.get("text_english") or "").strip()
            raw_end_cues = [end_text] if end_text else []

        if raw_end_cues:
            end_duration = float(end_card.get("duration_s", 4.0))
            end_audio: Optional[float] = None
            if not use_planned_only and audio_dir:
                end_scene_num = len(shots) + 1
                for cand in [
                    audio_dir / "end_card.wav",
                    audio_dir / f"scene_{end_scene_num:02d}.wav",
                ]:
                    dur = get_audio_duration_seconds(cand)
                    if dur is not None and dur > 0:
                        end_audio = dur
                        break
            dur_used = end_audio if end_audio is not None else end_duration

            char_counts = [max(1, len(re_sub(c))) for c in raw_end_cues]
            total_chars = sum(char_counts)
            shot_start = current_time
            shot_accum = 0.0

            for i, cue_text in enumerate(raw_end_cues):
                prop = char_counts[i] / float(total_chars)
                cue_dur = round(dur_used * prop, 3)
                if i == len(raw_end_cues) - 1:
                    cue_dur = round(dur_used - shot_accum, 3)

                start_t = round(shot_start + shot_accum, 3)
                end_t = round(start_t + cue_dur, 3)
                shot_accum += cue_dur

                cues.append(
                    SubtitleCue(
                        index=cue_idx,
                        scene_id="end_card",
                        start_seconds=start_t,
                        end_seconds=end_t,
                        text=cue_text,
                        duration_source="actual_audio" if end_audio else "planned_storyboard",
                    )
                )
                cue_idx += 1

            timing_notes.append(f"End card: duration={dur_used:.2f}s")

    return cues, timing_notes


def re_sub(text: str) -> str:
    """Return text stripped of newlines and extra whitespace for character counting."""
    return "".join(text.split())


def export_srt(cues: List[SubtitleCue]) -> str:
    """Generate standard SubRip (.srt) formatted text."""
    blocks: List[str] = []
    for cue in cues:
        start_str = format_srt_timestamp(cue.start_seconds)
        end_str = format_srt_timestamp(cue.end_seconds)
        blocks.append(f"{cue.index}\n{start_str} --> {end_str}\n{cue.text}\n")
    return "\n".join(blocks).strip() + "\n"


def export_vtt(cues: List[SubtitleCue]) -> str:
    """Generate standard WebVTT (.vtt) formatted text."""
    lines: List[str] = ["WEBVTT\n"]
    for cue in cues:
        start_str = format_vtt_timestamp(cue.start_seconds)
        end_str = format_vtt_timestamp(cue.end_seconds)
        lines.append(f"{cue.index}")
        lines.append(f"{start_str} --> {end_str}")
        lines.append(f"{cue.text}\n")
    return "\n".join(lines).strip() + "\n"


def validate_srt_cues(cues: List[SubtitleCue]) -> Tuple[bool, List[str]]:
    """Validate that SRT cues are strictly monotonic, non-overlapping, and non-empty."""
    errors: List[str] = []
    prev_end = -1.0
    for cue in cues:
        if not cue.text.strip():
            errors.append(f"Cue {cue.index} ({cue.scene_id}) has empty text.")
        if cue.start_seconds < 0:
            errors.append(f"Cue {cue.index} start time is negative ({cue.start_seconds}).")
        if cue.end_seconds <= cue.start_seconds:
            errors.append(f"Cue {cue.index} duration is non-positive ({cue.start_seconds} -> {cue.end_seconds}).")
        if cue.start_seconds < prev_end - 0.001:
            errors.append(
                f"Cue {cue.index} overlaps previous cue (starts at {cue.start_seconds:.2f}s, prev ended at {prev_end:.2f}s)."
            )
        prev_end = cue.end_seconds
    return len(errors) == 0, errors


def export_subtitles(
    storyboard_path: Path | str,
    output_srt_path: Optional[Path | str] = None,
    output_vtt_path: Optional[Path | str] = None,
    audio_dir: Optional[Path | str] = None,
    use_planned_only: bool = False,
    runs_log_path: Optional[Path | str] = None,
    log_to_runs: bool = True,
    validate: bool = True,
) -> Dict[str, Any]:
    """Execute complete subtitle export pipeline and return paths and metadata."""
    t0 = datetime.now(timezone.utc)
    storyboard_file = Path(storyboard_path)
    if validate and storyboard_file.resolve() == (PROJECT_ROOT / "storyboard.json").resolve():
        validate_or_exit(storyboard_file)

    project_root = storyboard_file.parent
    primary_srt = Path(output_srt_path) if output_srt_path else project_root / "outputs" / "radio_cut_v1.en.srt"
    mirror_srt = project_root / "assets" / "subtitles" / "subtitles.srt"
    vtt_out = Path(output_vtt_path) if output_vtt_path else project_root / "assets" / "subtitles" / "subtitles.vtt"

    if audio_dir is None:
        cand_out = project_root / "outputs" / "narration"
        cand_assets = project_root / "assets" / "audio" / "narration"
        audio_path = cand_out if cand_out.exists() else cand_assets
    else:
        audio_path = Path(audio_dir)

    with open(storyboard_file, "r", encoding="utf-8") as f:
        storyboard = json.load(f)

    cues, notes = calculate_subtitle_timings(
        storyboard=storyboard,
        audio_dir=audio_path,
        use_planned_only=use_planned_only,
        include_end_card=True,
    )

    is_valid, validation_errors = validate_srt_cues(cues)
    if not is_valid:
        raise ValueError(f"Subtitle validation failed: {validation_errors}")

    srt_content = export_srt(cues)
    vtt_content = export_vtt(cues)

    primary_srt.parent.mkdir(parents=True, exist_ok=True)
    mirror_srt.parent.mkdir(parents=True, exist_ok=True)
    vtt_out.parent.mkdir(parents=True, exist_ok=True)

    with open(primary_srt, "w", encoding="utf-8") as f:
        f.write(srt_content)
    with open(mirror_srt, "w", encoding="utf-8") as f:
        f.write(srt_content)
    with open(vtt_out, "w", encoding="utf-8") as f:
        f.write(vtt_content)

    logger.info("[SUCCESS] Generated primary SRT subtitle: %s (%d cues)", primary_srt, len(cues))
    total_duration = cues[-1].end_seconds if cues else 0.0
    latency = (datetime.now(timezone.utc) - t0).total_seconds()

    if log_to_runs:
        log_call(
            stage="subtitles",
            model=None,
            params={
                "cue_count": len(cues),
                "total_duration_s": total_duration,
                "output_srt": str(primary_srt),
                "use_planned_only": use_planned_only,
            },
            seed=None,
            latency_s=latency,
            cost_usd=0.0,
            status="success",
            runs_file=runs_log_path,
        )

    return {
        "srt_path": str(primary_srt),
        "vtt_path": str(vtt_out),
        "total_duration_seconds": total_duration,
        "cues_count": len(cues),
        "timing_notes": notes,
    }


def generate_subtitles(
    storyboard_path: Path | str,
    output_srt_path: Path | str,
    output_vtt_path: Path | str,
    audio_dir: Optional[Path | str] = None,
    use_planned_only: bool = False,
    runs_log_path: Optional[Path | str] = None,
) -> Tuple[str, str]:
    """Compatibility wrapper for tests."""
    res = export_subtitles(
        storyboard_path=storyboard_path,
        output_srt_path=output_srt_path,
        output_vtt_path=output_vtt_path,
        audio_dir=audio_dir,
        use_planned_only=use_planned_only,
        runs_log_path=runs_log_path,
        validate=False,
    )
    return res["srt_path"], res["vtt_path"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Export synchronized SRT and WebVTT subtitles")
    parser.add_argument("--storyboard", default=None, help="Path to storyboard.json")
    parser.add_argument("--output-srt", default=None, help="Path to write SRT subtitle file")
    parser.add_argument("--output-vtt", default=None, help="Path to write WebVTT subtitle file")
    parser.add_argument("--audio-dir", default=None, help="Directory containing narration WAV files")
    parser.add_argument("--planned-only", action="store_true", help="Force storyboard planned timings")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent.parent
    storyboard_path = Path(args.storyboard) if args.storyboard else project_root / "storyboard.json"

    res = export_subtitles(
        storyboard_path=storyboard_path,
        output_srt_path=args.output_srt,
        output_vtt_path=args.output_vtt,
        audio_dir=args.audio_dir,
        use_planned_only=args.planned_only,
    )

    print("\n=== Subtitle Generation Summary ===")
    print(f"Output SRT:     {res['srt_path']}")
    print(f"Output VTT:     {res['vtt_path']}")
    print(f"Total Cues:     {res['cues_count']}")
    print(f"Total Duration: {res['total_duration_seconds']:.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
