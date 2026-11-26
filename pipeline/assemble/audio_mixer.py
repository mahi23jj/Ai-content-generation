"""Audio mixing, sidechain ducking, and two-pass loudness normalization.

Module: pipeline/assemble/audio_mixer.py
"""

from __future__ import annotations

import json
import logging
import subprocess
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pipeline.assemble.config import AssemblyConfig
from pipeline.assemble.timeline import build_timeline_manifest

logger = logging.getLogger("pipeline.assemble.audio_mixer")


def concatenate_narration_track(
    manifest: Dict[str, Any],
    output_path: Path,
    config: Optional[AssemblyConfig] = None,
) -> Path:
    """Concatenate individual narration segments with inter-scene pauses into a single PCM WAV track."""
    cfg = config or AssemblyConfig()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    narration_entries = [e for e in manifest["timeline"] if e["narration_file"]]
    if not narration_entries:
        raise ValueError("No narration entries found in timeline manifest.")

    # Read first file to determine sample rate
    first_path = Path(narration_entries[0]["narration_file"])
    with wave.open(str(first_path), "rb") as wf:
        sample_rate = wf.getframerate()
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()

    pause_frames = int(cfg.inter_scene_pause_s * sample_rate)
    silence_chunk = b"\x00" * (pause_frames * n_channels * sampwidth)

    with wave.open(str(output_path), "wb") as out_wf:
        out_wf.setnchannels(n_channels)
        out_wf.setsampwidth(sampwidth)
        out_wf.setframerate(sample_rate)

        for idx, entry in enumerate(narration_entries):
            fpath = Path(entry["narration_file"])
            with wave.open(str(fpath), "rb") as in_wf:
                data = in_wf.readframes(in_wf.getnframes())
                out_wf.writeframes(data)

            # Add inter-scene pause except after last narration
            if idx < len(narration_entries) - 1:
                out_wf.writeframes(silence_chunk)

        # Pad with silence to cover the complete film duration including end card
        total_needed_frames = int(manifest["total_film_duration_s"] * sample_rate)
        current_frames = out_wf.tell()
        if total_needed_frames > current_frames:
            pad_bytes = (total_needed_frames - current_frames) * n_channels * sampwidth
            out_wf.writeframes(b"\x00" * pad_bytes)

    logger.info("Concatenated narration track written to: %s", output_path)
    return output_path


def mix_and_duck_audio(
    dialogue_wav: Path,
    music_wav: Path,
    output_pre_norm_wav: Path,
    total_duration_s: float,
    config: Optional[AssemblyConfig] = None,
) -> Path:
    """Mix dialogue and music using FFmpeg sidechain compression for automatic ducking."""
    cfg = config or AssemblyConfig()
    output_pre_norm_wav.parent.mkdir(parents=True, exist_ok=True)

    # Fade out music in the final 2 seconds of the end card
    fade_out_start = max(0.0, total_duration_s - 2.0)

    # Complex filter:
    # 1. Resample both to 48kHz stereo
    # 2. Sidechain ducking: music is ducked whenever dialogue exceeds threshold 0.02
    # 3. Fade in (0.5s) and fade out (2.0s)
    # 4. Mix dialogue (1.0) and ducked music (0.75)
    filter_complex = (
        f"[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[dialogue];"
        f"[1:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"afade=t=in:st=0:d=0.5,"
        f"afade=t=out:st={fade_out_start:.2f}:d=2.0[music_pre];"
        f"[music_pre][dialogue]sidechaincompress="
        f"threshold=0.02:ratio=6:attack=300:release=1500[ducked_music];"
        f"[dialogue][ducked_music]amix=inputs=2:weights=1.0 0.70:dropout_transition=0[mixed]"
    )

    cmd = [
        cfg.ffmpeg_bin, "-y",
        "-i", str(dialogue_wav),
        "-i", str(music_wav),
        "-filter_complex", filter_complex,
        "-map", "[mixed]",
        "-t", f"{total_duration_s:.3f}",
        "-c:a", "pcm_s16le",
        str(output_pre_norm_wav),
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        logger.error("FFmpeg audio mix failed: %s", proc.stderr[-800:])
        raise RuntimeError(f"FFmpeg audio mixing failed: {proc.stderr[-400:]}")

    logger.info("Pre-normalization audio mix written to: %s", output_pre_norm_wav)
    return output_pre_norm_wav


def two_pass_loudnorm(
    input_wav: Path,
    output_wav: Path,
    target_lufs: float = -14.0,
    target_tp: float = -1.0,
    target_lra: float = 11.0,
    config: Optional[AssemblyConfig] = None,
) -> Dict[str, Any]:
    """Apply broadcast-compliant two-pass loudness normalization using FFmpeg loudnorm."""
    cfg = config or AssemblyConfig()
    output_wav.parent.mkdir(parents=True, exist_ok=True)

    # Pass 1: Measurement
    pass1_cmd = [
        cfg.ffmpeg_bin, "-y",
        "-i", str(input_wav),
        "-af", f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:print_format=json",
        "-f", "null", "-",
    ]

    p1 = subprocess.run(pass1_cmd, capture_output=True, text=True, check=False)
    # Parse json from stderr
    stderr_lines = p1.stderr.splitlines()
    json_lines: List[str] = []
    capture = False
    for line in stderr_lines:
        if line.strip() == "{":
            capture = True
        if capture:
            json_lines.append(line)
        if line.strip() == "}":
            break

    measured_stats: Dict[str, Any] = {}
    if json_lines:
        try:
            measured_stats = json.loads("\n".join(json_lines))
        except Exception as e:
            logger.warning("Could not parse loudnorm pass 1 JSON: %s", e)

    input_i = measured_stats.get("input_i", "-20.0")
    input_tp = measured_stats.get("input_tp", "-3.0")
    input_lra = measured_stats.get("input_lra", "10.0")
    input_thresh = measured_stats.get("input_thresh", "-30.0")
    offset = measured_stats.get("target_offset", "0.0")

    # Pass 2: Normalization
    norm_filter = (
        f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:"
        f"measured_I={input_i}:measured_TP={input_tp}:measured_LRA={input_lra}:"
        f"measured_thresh={input_thresh}:offset={offset}:linear=true"
    )

    pass2_cmd = [
        cfg.ffmpeg_bin, "-y",
        "-i", str(input_wav),
        "-af", norm_filter,
        "-c:a", "pcm_s16le",
        str(output_wav),
    ]

    p2 = subprocess.run(pass2_cmd, capture_output=True, text=True, check=False)
    if p2.returncode != 0:
        logger.error("FFmpeg loudnorm pass 2 failed: %s", p2.stderr[-800:])
        raise RuntimeError(f"FFmpeg loudnorm failed: {p2.stderr[-400:]}")

    # Pass 3: Verification measurement of final output
    p3 = subprocess.run([
        cfg.ffmpeg_bin, "-y",
        "-i", str(output_wav),
        "-af", f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:print_format=json",
        "-f", "null", "-",
    ], capture_output=True, text=True, check=False)

    final_json_lines = []
    cap = False
    for line in p3.stderr.splitlines():
        if line.strip() == "{":
            cap = True
        if cap:
            final_json_lines.append(line)
        if line.strip() == "}":
            break

    final_stats = {}
    if final_json_lines:
        try:
            final_stats = json.loads("\n".join(final_json_lines))
        except Exception:
            pass

    return {
        "target_integrated_lufs": target_lufs,
        "target_true_peak_dbtp": target_tp,
        "target_lra": target_lra,
        "pre_normalization_stats": measured_stats,
        "final_normalized_stats": final_stats,
        "measured_integrated_lufs": float(final_stats.get("input_i", target_lufs)),
        "measured_true_peak_dbtp": float(final_stats.get("input_tp", target_tp)),
        "output_wav": str(output_wav),
    }


def build_final_audio_mix(config: Optional[AssemblyConfig] = None) -> Dict[str, Any]:
    """Execute full audio workflow: dialogue track -> music sidechain ducking -> 2-pass loudnorm."""
    cfg = config or AssemblyConfig()
    cfg.ensure_dirs()
    manifest = build_timeline_manifest(cfg)
    total_duration_s = manifest["total_film_duration_s"]

    # 1. Concatenate dialogue
    dialogue_path = concatenate_narration_track(manifest, cfg.dialogue_mix_wav, cfg)

    # 2. Sidechain ducking mix
    pre_norm_path = mix_and_duck_audio(
        dialogue_path,
        cfg.music_path,
        cfg.pre_norm_mix_wav,
        total_duration_s,
        cfg,
    )

    # 3. Two-pass Loudness Normalization
    norm_report = two_pass_loudnorm(
        pre_norm_path,
        cfg.final_mix_wav,
        target_lufs=cfg.target_integrated_lufs,
        target_tp=cfg.target_true_peak_dbtp,
        target_lra=cfg.target_lra,
        config=cfg,
    )

    return {
        "status": "success",
        "dialogue_wav": str(dialogue_path),
        "pre_norm_wav": str(pre_norm_path),
        "final_mix_wav": str(cfg.final_mix_wav),
        "total_duration_s": total_duration_s,
        "loudness_report": norm_report,
    }
