"""Phase 1 Orchestration Pipeline for 'The Two Medicines'.

Executes the Phase 1 pipeline stages in order:
1. Storyboard validation (validate_storyboard.py)
2. Subtitle generation (export_subtitles.py)
3. Amharic TTS narration generation (generate_tts.py)
4. Radio cut assembly and mixing (radio_cut.py)
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.assemble.radio_cut import assemble_radio_cut
from pipeline.narration.generate_tts import generate_narration
from pipeline.script.export_subtitles import generate_subtitles
from pipeline.validate_storyboard import validate_storyboard

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def run_phase1_pipeline(
    storyboard_path: Path | str = PROJECT_ROOT / "storyboard.json",
    schema_path: Path | str = PROJECT_ROOT / "schema" / "storyboard.schema.json",
    audio_dir: Path | str = PROJECT_ROOT / "assets" / "audio" / "narration",
    subtitles_srt: Path | str = PROJECT_ROOT / "assets" / "subtitles" / "subtitles.srt",
    subtitles_vtt: Path | str = PROJECT_ROOT / "assets" / "subtitles" / "subtitles.vtt",
    output_mp4: Path | str = PROJECT_ROOT / "outputs" / "radio_cut_v1.mp4",
    output_audio: Path | str = PROJECT_ROOT / "outputs" / "radio_cut_v1_audio.wav",
    music_path: Path | str = PROJECT_ROOT / "assets" / "audio" / "placeholder_music.wav",
    runs_log: Path | str = PROJECT_ROOT / "runs.jsonl",
    skip_tts: bool = False,
    force_tts: bool = False,
) -> int:
    """Run full Phase 1 sequence."""
    logger.info("=== STEP 1: VALIDATING STORYBOARD ===")
    is_valid, errors = validate_storyboard(storyboard_path, schema_path)
    if not is_valid:
        logger.error("Storyboard validation failed with %d error(s):", len(errors))
        for e in errors:
            logger.error("  - %s", e)
        return 1
    logger.info("Storyboard is valid.")

    logger.info("\n=== STEP 2: GENERATING NARRATION (GEMINI TTS) ===")
    if skip_tts:
        logger.info("Skipping TTS generation (--skip-tts flag passed).")
    else:
        try:
            tts_res = generate_narration(
                storyboard_path=storyboard_path,
                output_dir=audio_dir,
                force=force_tts,
                runs_log_path=runs_log,
            )
            if tts_res["failed"]:
                logger.error("TTS generation experienced failures: %s", tts_res["failed"])
                return 1
        except Exception as e:
            logger.warning(
                "TTS generation could not proceed: %s\n"
                "(If you have not set GEMINI_API_KEY yet, please configure it before running TTS).",
                e,
            )
            logger.info("Proceeding to subtitle generation with planned durations.")

    logger.info("\n=== STEP 3: EXPORTING SUBTITLES ===")
    srt_p, vtt_p = generate_subtitles(
        storyboard_path=storyboard_path,
        output_srt_path=subtitles_srt,
        output_vtt_path=subtitles_vtt,
        audio_dir=audio_dir,
        runs_log_path=runs_log,
    )
    logger.info("Subtitles exported: %s, %s", srt_p, vtt_p)

    logger.info("\n=== STEP 4: ASSEMBLING RADIO CUT ===")
    # Check if narration files exist
    target_narr_dir = Path(audio_dir)
    has_narration = all((target_narr_dir / f"scene_{i:02d}.wav").exists() for i in range(1, 8))

    if not has_narration:
        logger.warning(
            "Narration audio files (scene_01.wav .. scene_07.wav) are not yet present in %s.\n"
            "Radio cut audio mixing requires generated narration. "
            "Please run TTS with a valid GEMINI_API_KEY to assemble the final audio/video cut.",
            target_narr_dir,
        )
        return 0

    assemble_res = assemble_radio_cut(
        storyboard_path=storyboard_path,
        narration_dir=audio_dir,
        subtitle_path=subtitles_srt,
        music_path=music_path if Path(music_path).exists() else None,
        output_mp4_path=output_mp4,
        output_master_wav=output_audio,
        runs_log_path=runs_log,
    )
    logger.info("Radio Cut Assembly complete: %s", assemble_res)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run complete Phase 1 Radio Cut pipeline")
    parser.add_argument("--skip-tts", action="store_true", help="Skip TTS generation")
    parser.add_argument("--force-tts", action="store_true", help="Force TTS regeneration")
    args = parser.parse_args()

    return run_phase1_pipeline(skip_tts=args.skip_tts, force_tts=args.force_tts)


if __name__ == "__main__":
    sys.exit(main())
