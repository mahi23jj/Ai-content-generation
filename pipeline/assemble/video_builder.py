"""Video rendering pipeline for dual aspect ratio (16:9 horizontal & 9:16 vertical).

Module: pipeline/assemble/video_builder.py
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from pipeline.assemble.config import AssemblyConfig
from pipeline.assemble.end_card import generate_end_card_video
from pipeline.assemble.timeline import build_timeline_manifest

logger = logging.getLogger("pipeline.assemble.video_builder")


def prepare_shot_segment(
    video_path: Path,
    target_duration_s: float,
    aspect: str,
    crop_info: Dict[str, Any],
    output_segment_path: Path,
    fps: int = 24,
    config: Optional[AssemblyConfig] = None,
) -> Path:
    """Prepare normalized, extended, and cropped shot segment."""
    cfg = config or AssemblyConfig()
    output_segment_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Video extension: dynamic motion followed by restrained freeze frame to end of dialogue
    # Source duration is 1.5625s (25 frames @ 16fps)
    src_dur = 1.5625
    stop_dur = max(0.01, target_duration_s - src_dur)

    if aspect == "horizontal":
        # 16:9 native scaling (source is 1024x576)
        filter_str = (
            f"tpad=stop_mode=clone:stop_duration={stop_dur:.3f},"
            f"fps={fps},"
            f"scale=1920:1080:flags=lanczos,"
            f"format=yuv420p"
        )
        cmd = [
            cfg.ffmpeg_bin, "-y",
            "-i", str(video_path),
            "-vf", filter_str,
            "-t", f"{target_duration_s:.3f}",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "18",
            "-an",
            str(output_segment_path),
        ]
    else:
        # 9:16 vertical adaptation
        mode = crop_info.get("mode", "smart_crop")
        if mode == "blurred_extension":
            # Blurred background extension keeping all narrative objects visible
            filter_complex = (
                f"[0:v]tpad=stop_mode=clone:stop_duration={stop_dur:.3f},fps={fps},split=2[in1][in2];"
                f"[in1]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"boxblur=25:5,eq=brightness=-0.18[bg];"
                f"[in2]scale=1080:608:flags=lanczos[fg];"
                f"[bg][fg]overlay=0:(1920-608)/2,format=yuv420p[v]"
            )
            cmd = [
                cfg.ffmpeg_bin, "-y",
                "-i", str(video_path),
                "-filter_complex", filter_complex,
                "-map", "[v]",
                "-t", f"{target_duration_s:.3f}",
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "18",
                "-an",
                str(output_segment_path),
            ]
        else:
            # Smart crop keeping subject centered or framed
            crop_x = crop_info.get("crop_x", 350)
            crop_y = crop_info.get("crop_y", 0)
            crop_w = crop_info.get("crop_w", 324)
            crop_h = crop_info.get("crop_h", 576)
            filter_str = (
                f"tpad=stop_mode=clone:stop_duration={stop_dur:.3f},"
                f"fps={fps},"
                f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y},"
                f"scale=1080:1920:flags=lanczos,"
                f"format=yuv420p"
            )
            cmd = [
                cfg.ffmpeg_bin, "-y",
                "-i", str(video_path),
                "-vf", filter_str,
                "-t", f"{target_duration_s:.3f}",
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "18",
                "-an",
                str(output_segment_path),
            ]

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        logger.error("Segment prep failed for %s (%s): %s", video_path.name, aspect, proc.stderr[-500:])
        raise RuntimeError(f"Segment prep failed: {proc.stderr[-300:]}")

    return output_segment_path


def render_full_film(
    aspect: str,
    output_mp4: Path,
    final_audio_wav: Path,
    config: Optional[AssemblyConfig] = None,
) -> Path:
    """Assemble all extended shot segments, concatenate, burn subtitles, and mux normalized audio."""
    cfg = config or AssemblyConfig()
    cfg.ensure_dirs()
    manifest = build_timeline_manifest(cfg)

    logger.info("Starting %s render (Target: %s)...", aspect, output_mp4)
    temp_dir = cfg.intermediate_dir / f"segments_{aspect}"
    temp_dir.mkdir(parents=True, exist_ok=True)

    segment_files: List[Path] = []

    # 1. Prepare individual shot segments
    for entry in manifest["timeline"]:
        if entry["shot_id"] == "end_card":
            # Generate end card segment
            end_card_seg = temp_dir / f"segment_end_card.mp4"
            if not end_card_seg.exists() or end_card_seg.stat().st_size < 1000:
                generate_end_card_video(
                    aspect=aspect,
                    output_path=end_card_seg,
                    duration_s=entry["duration_s"],
                    fps=cfg.fps,
                    config=cfg,
                )
            segment_files.append(end_card_seg)
        else:
            seg_path = temp_dir / f"segment_{entry['shot_id']}.mp4"
            if not seg_path.exists() or seg_path.stat().st_size < 1000:
                prepare_shot_segment(
                    video_path=Path(entry["video_file"]),
                    target_duration_s=entry["duration_s"],
                    aspect=aspect,
                    crop_info=entry["crop_vertical"] if aspect == "vertical" else {},
                    output_segment_path=seg_path,
                    fps=cfg.fps,
                    config=cfg,
                )
            segment_files.append(seg_path)

    # 2. Concat demuxer list
    concat_list = temp_dir / "concat_list.txt"
    with open(concat_list, "w", encoding="utf-8") as f:
        for seg in segment_files:
            esc = str(seg.resolve()).replace("\\", "/")
            f.write(f"file '{esc}'\n")

    # 3. Concatenate video stream
    raw_video_concat = temp_dir / "raw_video_concat.mp4"
    concat_cmd = [
        cfg.ffmpeg_bin, "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_list),
        "-c", "copy",
        str(raw_video_concat),
    ]
    p_cat = subprocess.run(concat_cmd, capture_output=True, text=True, check=False)
    if p_cat.returncode != 0:
        raise RuntimeError(f"Concat failed: {p_cat.stderr[-400:]}")

    # 4. Final Mux: burn subtitles, add normalized audio, and faststart MP4
    sub_path = cfg.subtitles_srt.resolve()
    sub_esc = str(sub_path).replace("\\", "/").replace(":", "\\:")

    if aspect == "horizontal":
        sub_style = "FontSize=24,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=3,Outline=2,Shadow=1,MarginV=45"
    else:
        # Vertical 9:16 safe area (placed comfortably above lower mobile HUDs)
        sub_style = "FontSize=34,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=3,Outline=2,Shadow=1,MarginV=260"

    mux_cmd = [
        cfg.ffmpeg_bin, "-y",
        "-i", str(raw_video_concat),
        "-i", str(final_audio_wav),
        "-vf", f"subtitles='{sub_esc}':force_style='{sub_style}'",
        "-c:v", "libx264",
        "-preset", "slow",
        "-crf", "17",
        "-c:a", "aac",
        "-b:a", "256k",
        "-pix_fmt", "yuv420p",
        "-shortest",
        "-movflags", "+faststart",
        str(output_mp4),
    ]

    p_mux = subprocess.run(mux_cmd, capture_output=True, text=True, check=False)
    if p_mux.returncode != 0:
        logger.error("Final mux failed: %s", p_mux.stderr[-800:])
        raise RuntimeError(f"Final mux failed: {p_mux.stderr[-400:]}")

    logger.info("Successfully exported %s MP4 to: %s", aspect, output_mp4)
    return output_mp4
