"""Backward-compatible wrapper for assemble_radio."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.assemble_radio import (
    apply_audio_ducking,
    assemble_radio_cut,
    build_ffmpeg_video_command,
    combine_narration_segments,
    find_ffmpeg,
    generate_synthetic_placeholder_music,
    main,
    mix_radio_cut_audio,
    read_wav_samples_mono,
    write_wav_samples_16bit,
)

def render_radio_cut_video(*args, **kwargs):
    # Backward compatibility shim
    return assemble_radio_cut(*args, **kwargs)

if __name__ == "__main__":
    sys.exit(main())
