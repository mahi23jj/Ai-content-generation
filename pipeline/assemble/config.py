"""Configuration and path resolutions for film assembly pipeline.

Module: pipeline/assemble/config.py
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def resolve_ffmpeg_binary(binary_name: str = "ffmpeg") -> str:
    """Find system or WinGet FFmpeg/FFprobe binary path."""
    which_bin = shutil.which(binary_name)
    if which_bin:
        return which_bin

    # Common Windows WinGet locations
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        gyan = (
            Path(local_app)
            / "Microsoft"
            / "WinGet"
            / "Packages"
            / "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe"
            / "ffmpeg-9.1-full_build"
            / "bin"
            / f"{binary_name}.exe"
        )
        if gyan.exists():
            return str(gyan)

    return binary_name


@dataclass
class AssemblyConfig:
    """Settings and paths for dual-aspect-ratio final film assembly."""

    project_root: Path = PROJECT_ROOT
    storyboard_path: Path = field(default_factory=lambda: PROJECT_ROOT / "storyboard.json")
    narration_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "narration")
    video_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "assets" / "video")
    music_path: Path = field(default_factory=lambda: PROJECT_ROOT / "assets" / "music" / "selected" / "soundtrack.wav")
    subtitles_srt: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "radio_cut_v1.en.srt")

    # Output directories
    output_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs")
    final_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "final")
    intermediate_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "intermediate")
    review_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "review")

    # Target delivery files
    horizontal_mp4: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "final" / "the_two_medicines_horizontal_16x9.mp4")
    vertical_mp4: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "final" / "the_two_medicines_vertical_9x16.mp4")

    # Audio targets
    dialogue_mix_wav: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "intermediate" / "dialogue_mix.wav")
    pre_norm_mix_wav: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "intermediate" / "final_mix_pre_normalization.wav")
    final_mix_wav: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "intermediate" / "final_mix.wav")

    # Review outputs
    horizontal_contact_sheet: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "review" / "horizontal_contact_sheet.jpg")
    vertical_contact_sheet: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "review" / "vertical_contact_sheet.jpg")
    assembly_report_json: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "review" / "assembly_report.json")
    manifest_json: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "review" / "timeline_manifest.json")

    # Audio Specs
    inter_scene_pause_s: float = 0.400
    target_integrated_lufs: float = -14.0
    target_true_peak_dbtp: float = -1.5
    target_lra: float = 11.0
    ducking_attenuation_db: float = -14.4

    # Video Specs
    fps: int = 24
    end_card_duration_s: float = 3.0

    ffmpeg_bin: str = field(default_factory=lambda: resolve_ffmpeg_binary("ffmpeg"))
    ffprobe_bin: str = field(default_factory=lambda: resolve_ffmpeg_binary("ffprobe"))

    def ensure_dirs(self) -> None:
        for d in [self.final_dir, self.intermediate_dir, self.review_dir]:
            d.mkdir(parents=True, exist_ok=True)
