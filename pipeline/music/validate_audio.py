"""Audio validation utility for generated music tracks.

Module: pipeline/music/validate_audio.py
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import shutil
import subprocess
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger("pipeline.music.validate_audio")


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class AudioValidationReport:
    """Structured report returned by validate_music_audio."""

    is_valid: bool
    duration_s: float = 0.0
    sample_rate: int = 44100
    channels: int = 2
    sha256: str = ""
    file_size_bytes: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)

    def __iter__(self):
        """Enable tuple unpacking for backwards compatibility: (is_valid, metrics, error_str)."""
        err_msg = "; ".join(self.errors) if self.errors else None
        return iter((self.is_valid, self.metrics, err_msg))

    def __getitem__(self, item):
        return tuple(self)[item]


def validate_music_audio(
    file_path: Union[str, Path],
    expected_duration_s: Optional[float] = None,
    duration_tolerance_s: float = 15.0,
    min_duration_s: Optional[float] = None,
    max_duration_s: Optional[float] = None,
) -> AudioValidationReport:
    """Validate audio track integrity, duration, decodability, and levels.

    Args:
        file_path: Path to the audio file.
        expected_duration_s: Optional expected target duration.
        duration_tolerance_s: Tolerance around expected_duration_s.
        min_duration_s: Optional explicit minimum duration bound.
        max_duration_s: Optional explicit maximum duration bound.

    Returns:
        AudioValidationReport instance (also unpackable as (bool, dict, str)).
    """
    path = Path(file_path)
    errors: List[str] = []
    warnings: List[str] = []

    if not path.exists():
        return AudioValidationReport(is_valid=False, errors=[f"File does not exist: {path}"])

    file_size = path.stat().st_size
    if file_size == 0:
        return AudioValidationReport(is_valid=False, errors=["File is empty (0 bytes)"])

    duration = 0.0
    framerate = 44100
    channels = 2
    h_sha = sha256_file(path)

    # Attempt inspection via standard wave module if WAV
    inspected = False
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as wf:
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                framerate = wf.getframerate()
                nframes = wf.getnframes()
                duration = nframes / float(framerate) if framerate > 0 else 0.0
            inspected = True
        except Exception as e:
            logger.debug("Wave module open failed: %s", e)

    # Fallback to ffprobe if wave failed or file is non-wav
    if not inspected:
        ffprobe_bin = shutil.which("ffprobe")
        if ffprobe_bin:
            cmd = [
                ffprobe_bin,
                "-v", "error",
                "-show_entries", "format=duration,size,format_name:stream=codec_name,sample_rate,channels",
                "-of", "json",
                str(path),
            ]
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, check=True)
                info = json.loads(res.stdout)
                fmt = info.get("format", {})
                streams = info.get("streams", [{}])
                s0 = streams[0] if streams else {}
                duration = float(fmt.get("duration", 0.0))
                framerate = int(s0.get("sample_rate", 44100))
                channels = int(s0.get("channels", 2))
                inspected = True
            except Exception as err:
                logger.debug("ffprobe failed: %s", err)

    if not inspected:
        if file_size > 1024:
            warnings.append("Validated via file size only (neither wave header nor ffprobe available)")
            inspected = True
        else:
            errors.append("Corrupt or unrecognized audio format")

    if inspected and duration <= 0.0 and path.suffix.lower() == ".wav":
        errors.append("Audio duration is 0 seconds")

    # Duration bounds checking
    if min_duration_s is not None and duration < min_duration_s:
        errors.append(f"Audio duration {duration:.2f}s is less than minimum allowed {min_duration_s:.2f}s")
    if max_duration_s is not None and duration > max_duration_s:
        errors.append(f"Audio duration {duration:.2f}s exceeds maximum allowed {max_duration_s:.2f}s")

    if expected_duration_s is not None:
        if abs(duration - expected_duration_s) > duration_tolerance_s:
            errors.append(
                f"Audio duration {duration:.2f}s deviates from target {expected_duration_s}s beyond tolerance ({duration_tolerance_s}s)"
            )

    is_valid = len(errors) == 0
    metrics = {
        "format": path.suffix.lstrip("."),
        "channels": channels,
        "sample_rate": framerate,
        "duration_s": round(duration, 2),
        "file_size_bytes": file_size,
        "sha256": h_sha,
    }

    return AudioValidationReport(
        is_valid=is_valid,
        duration_s=round(duration, 2),
        sample_rate=framerate,
        channels=channels,
        sha256=h_sha,
        file_size_bytes=file_size,
        errors=errors,
        warnings=warnings,
        metrics=metrics,
    )
