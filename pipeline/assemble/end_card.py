"""Programmatic End-Card generation for 16:9 and 9:16 aspect ratios.

Module: pipeline/assemble/end_card.py
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Dict, Optional

from pipeline.assemble.config import AssemblyConfig

logger = logging.getLogger("pipeline.assemble.end_card")


def generate_end_card_video(
    aspect: str,
    output_path: Path,
    duration_s: float = 3.0,
    fps: int = 24,
    config: Optional[AssemblyConfig] = None,
) -> Path:
    """Generate programmatic title & disclosure end-card clip for 16:9 or 9:16."""
    cfg = config or AssemblyConfig()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    resolution = "1920x1080" if aspect == "horizontal" else "1080x1920"

    # We use an ASS subtitle card to render clean typography with libass on black canvas
    ass_path = output_path.with_suffix(".ass")

    # Font sizes and positioning tailored to horizontal vs vertical
    if aspect == "horizontal":
        title_font = 48
        body_font = 34
        disc_font = 22
        margin_v = 180
    else:
        title_font = 54
        body_font = 38
        disc_font = 26
        margin_v = 380

    ass_content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {"1920" if aspect == "horizontal" else "1080"}
PlayResY: {"1080" if aspect == "horizontal" else "1920"}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Title,Arial,{title_font},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,2,1,5,40,40,{margin_v},1
Style: Subtitle,Arial,{body_font},&H00F0D090,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,2,1,5,40,40,{margin_v + 120},1
Style: Disclosure,Arial,{disc_font},&H00AAAAAA,&H000000FF,&H00000000,&H80000000,0,-1,0,0,100,100,0,0,1,1,0,5,40,40,{margin_v + 240},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:{duration_s:05.2f},Title,,0,0,0,,{{\\fade(400,400)}}The Two Medicines\\Nሁለቱ መድኃኒቶች
Dialogue: 0,0:00:00.00,0:00:{duration_s:05.2f},Subtitle,,0,0,0,,{{\\fade(400,400)}}Meserete Timihirt — Reading and writing for life.\\Nመሠረተ ትምህርት — ማንበብና መጻፍ ለሕይወት።
Dialogue: 0,0:00:00.00,0:00:{duration_s:05.2f},Disclosure,,0,0,0,,{{\\fade(400,400)}}Made with AI | Dramatic fiction inspired by historic adult literacy awareness promotions.
"""
    ass_path.write_text(ass_content, encoding="utf-8")

    ass_esc = str(ass_path).replace("\\", "/").replace(":", "\\:")
    cmd = [
        cfg.ffmpeg_bin, "-y",
        "-f", "lavfi", "-i", f"color=c=0x0b0d13:s={resolution}:r={fps}:d={duration_s:.3f}",
        "-vf", f"subtitles='{ass_esc}'",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-t", f"{duration_s:.3f}",
        str(output_path),
    ]

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        logger.error("Failed generating end card %s: %s", aspect, res.stderr[-500:])
        raise RuntimeError(f"Failed to generate end card: {res.stderr[-300:]}")

    logger.info("End card video generated: %s (%s)", output_path, aspect)
    return output_path
