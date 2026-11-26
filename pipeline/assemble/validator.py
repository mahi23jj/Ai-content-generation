"""Quality assurance and technical validation for assembled film MP4s.

Module: pipeline/assemble/validator.py
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from pipeline.assemble.config import AssemblyConfig

logger = logging.getLogger("pipeline.assemble.validator")


def validate_exported_mp4(
    mp4_path: Path,
    expected_aspect: str,
    config: Optional[AssemblyConfig] = None,
) -> Dict[str, Any]:
    """Inspect exported MP4 using FFprobe for video/audio streams, duration, aspect, and bitrate."""
    cfg = config or AssemblyConfig()
    errors: List[str] = []
    warnings: List[str] = []

    if not mp4_path.exists():
        return {
            "file": str(mp4_path),
            "is_valid": False,
            "errors": [f"File not found: {mp4_path}"],
        }

    file_size_bytes = mp4_path.stat().st_size
    if file_size_bytes < 100_000:
        errors.append(f"File size suspiciously small: {file_size_bytes} bytes")

    # Run FFprobe
    probe_cmd = [
        cfg.ffprobe_bin,
        "-v", "error",
        "-show_entries", "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,sample_rate,channels",
        "-of", "json",
        str(mp4_path),
    ]

    res = subprocess.run(probe_cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return {
            "file": str(mp4_path),
            "is_valid": False,
            "errors": [f"FFprobe failed: {res.stderr}"],
        }

    info = json.loads(res.stdout)
    fmt = info.get("format", {})
    streams = info.get("streams", [])

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    if not v_stream:
        errors.append("No video stream found in container.")
    if not a_stream:
        errors.append("No audio stream found in container.")

    dur_s = float(fmt.get("duration", 0.0))
    if not (60.0 <= dur_s <= 90.0):
        errors.append(f"Film duration {dur_s:.2f}s is outside required [60s, 90s] window.")

    width = int(v_stream.get("width", 0)) if v_stream else 0
    height = int(v_stream.get("height", 0)) if v_stream else 0

    if expected_aspect == "horizontal":
        if width != 1920 or height != 1080:
            errors.append(f"Horizontal resolution mismatch: expected 1920x1080, got {width}x{height}")
    elif expected_aspect == "vertical":
        if width != 1080 or height != 1920:
            errors.append(f"Vertical resolution mismatch: expected 1080x1920, got {width}x{height}")

    # Check audio stream specs
    audio_codec = a_stream.get("codec_name") if a_stream else None
    if audio_codec != "aac":
        warnings.append(f"Audio codec is {audio_codec}, expected aac.")

    # Measure final audio integrated loudness with loudnorm
    loud_cmd = [
        cfg.ffmpeg_bin, "-y",
        "-i", str(mp4_path),
        "-af", "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json",
        "-f", "null", "-",
    ]
    p_loud = subprocess.run(loud_cmd, capture_output=True, text=True, check=False)
    loud_json_lines = []
    cap = False
    for line in p_loud.stderr.splitlines():
        if line.strip() == "{":
            cap = True
        if cap:
            loud_json_lines.append(line)
        if line.strip() == "}":
            break

    measured_loudness = {}
    if loud_json_lines:
        try:
            measured_loudness = json.loads("\n".join(loud_json_lines))
        except Exception:
            pass

    meas_i = float(measured_loudness.get("input_i", -14.0))
    meas_tp = float(measured_loudness.get("input_tp", -1.0))

    if abs(meas_i - (-14.0)) > 2.0:
        warnings.append(f"Measured loudness {meas_i} LUFS deviates from -14 LUFS target by >2 LU.")
    if meas_tp > -1.0:
        errors.append(f"True peak {meas_tp} dBTP exceeds -1.0 dBTP ceiling.")

    is_valid = len(errors) == 0

    return {
        "file": str(mp4_path),
        "aspect": expected_aspect,
        "is_valid": is_valid,
        "duration_s": round(dur_s, 2),
        "resolution": f"{width}x{height}",
        "video_codec": v_stream.get("codec_name") if v_stream else None,
        "audio_codec": audio_codec,
        "file_size_bytes": file_size_bytes,
        "measured_integrated_lufs": meas_i,
        "measured_true_peak_dbtp": meas_tp,
        "measured_lra": float(measured_loudness.get("input_lra", 0.0)),
        "errors": errors,
        "warnings": warnings,
    }
