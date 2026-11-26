"""Contact sheet generation and visual quality inspection.

Module: pipeline/assemble/contact_sheet.py
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from pipeline.assemble.config import AssemblyConfig

logger = logging.getLogger("pipeline.assemble.contact_sheet")

# Key visual sampling timestamps: opening, key turning points, medicine exchange, tragedy, reflection, end card
SAMPLE_TIMESTAMPS = [
    2.0,   # Shot 01: Village establishing
    10.0,  # Shot 02: Father & sick child
    22.0,  # Shot 03: Pharmacy counter
    29.0,  # Shot 04: Illiteracy disclosure
    40.0,  # Shot 05: Two medicines in hands
    51.0,  # Shot 06: Walking on road
    58.0,  # Shot 07: Handshake medicine switch
    70.0,  # Shot 08: Bedside administration
    81.0,  # Shot 09: Father in grief on stool
    87.0,  # End card: Title & literacy disclosure
]


def generate_contact_sheet(
    video_path: Path,
    output_image: Path,
    aspect: str,
    config: Optional[AssemblyConfig] = None,
) -> Path:
    """Generate a multi-frame contact sheet for visual composition review."""
    cfg = config or AssemblyConfig()
    output_image.parent.mkdir(parents=True, exist_ok=True)

    # Frame extraction timestamps into select expression
    select_expr = "+".join(f"between(t\\,{ts - 0.05:.2f}\\,{ts + 0.05:.2f})" for ts in SAMPLE_TIMESTAMPS)

    if aspect == "horizontal":
        # 10 frames arranged in a 2x5 grid of 480x270 tiles -> 2400x540
        vf = f"select='{select_expr}',scale=480:270,tile=5x2"
    else:
        # Vertical 10 frames in 2 rows of 5 tiles -> 270x480 each -> 1350x960
        vf = f"select='{select_expr}',scale=270:480,tile=5x2"

    cmd = [
        cfg.ffmpeg_bin, "-y",
        "-i", str(video_path),
        "-vf", vf,
        "-fps_mode", "vfr",
        "-frames:v", "1",
        str(output_image),
    ]

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        logger.warning("Tile contact sheet filter failed, falling back to simple montage: %s", res.stderr[-400:])
        # Fallback: extract single center hero frame
        fb_cmd = [
            cfg.ffmpeg_bin, "-y",
            "-ss", "40.0",
            "-i", str(video_path),
            "-frames:v", "1",
            str(output_image),
        ]
        subprocess.run(fb_cmd, capture_output=True, text=True, check=False)

    logger.info("Contact sheet saved: %s", output_image)
    return output_image
