"""Radio Cut Assembly Module for 'The Two Medicines'.

Orchestrates Phase 1 Audio Assembly & Video Encoding:
1. Audio mixing and ducking in pure Python (wave/struct), with zero binary dependencies.
   Always outputs master mixed audio to outputs/radio_cut_v1_audio.wav.
2. English subtitle extraction and synchronization into outputs/radio_cut_v1.en.srt.
3. If FFmpeg is found on PATH (shutil.which) or standard local paths, encodes
   outputs/radio_cut_v1.mp4 with H.264 + AAC, black canvas, and either burned-in
   or soft (mov_text) subtitles.
4. If FFmpeg is missing, logs clear platform installation instructions and exits
   gracefully with status=ok_fallback_wav.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import shutil
import struct
import subprocess
import sys
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.common import log_call
from pipeline.script.export_subtitles import export_subtitles
from pipeline.validate import validate_or_exit

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def read_wav_samples_mono(file_path: Path, target_sample_rate: int = 24000) -> Tuple[List[float], int]:
    """Read a WAV file and return normalized float samples [-1.0, 1.0] in mono."""
    if not file_path.exists():
        raise FileNotFoundError(f"Audio file not found: {file_path}")

    with wave.open(str(file_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        nframes = wf.getnframes()
        raw_bytes = wf.readframes(nframes)

    if sampwidth != 2:
        raise ValueError(f"Only 16-bit PCM WAV is supported directly (got {sampwidth * 8}-bit in {file_path})")

    total_samples = len(raw_bytes) // 2
    raw_ints = struct.unpack(f"<{total_samples}h", raw_bytes)

    if channels == 1:
        mono_samples = [s / 32768.0 for s in raw_ints]
    else:
        mono_samples = []
        for i in range(0, total_samples, channels):
            chan_avg = sum(raw_ints[i + c] for c in range(channels)) / float(channels)
            mono_samples.append(chan_avg / 32768.0)

    if framerate != target_sample_rate and framerate > 0:
        ratio = float(target_sample_rate) / float(framerate)
        target_len = int(round(len(mono_samples) * ratio))
        resampled = []
        for i in range(target_len):
            src_idx = i / ratio
            idx0 = int(src_idx)
            idx1 = min(idx0 + 1, len(mono_samples) - 1)
            frac = src_idx - idx0
            val = (1.0 - frac) * mono_samples[idx0] + frac * mono_samples[idx1]
            resampled.append(val)
        return resampled, target_sample_rate

    return mono_samples, framerate


def write_wav_samples_16bit(samples: List[float], output_path: Path, sample_rate: int = 24000) -> None:
    """Write normalized float samples [-1.0, 1.0] to a 16-bit mono WAV file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    clamped_ints = []
    for s in samples:
        val = max(-1.0, min(1.0, s))
        clamped_ints.append(int(round(val * 32767.0)))

    packed = struct.pack(f"<{len(clamped_ints)}h", *clamped_ints)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(packed)


def generate_synthetic_placeholder_music(
    duration_seconds: float,
    output_path: Path,
    sample_rate: int = 24000,
) -> Path:
    """Generate a clean synthetic traditional Ethiopian pentatonic drone (Tizita-like mood)."""
    total_samples = int(duration_seconds * sample_rate)
    samples: List[float] = []

    f_fund = 110.0  # A2
    f_fifth = 165.0  # E3
    f_third = 137.5  # C#3
    f_octave = 220.0  # A3

    fade_samples = int(min(2.0, duration_seconds / 4.0) * sample_rate)

    for i in range(total_samples):
        t = i / float(sample_rate)
        s1 = 0.35 * math.sin(2.0 * math.pi * f_fund * t)
        s2 = 0.25 * math.sin(2.0 * math.pi * f_fifth * t + 0.5)
        s3 = 0.15 * math.sin(2.0 * math.pi * f_third * t + 1.0)
        s4 = 0.10 * math.sin(2.0 * math.pi * f_octave * t + 1.5)
        s_trem = (s1 + s2 + s3 + s4) * (0.85 + 0.15 * math.sin(2.0 * math.pi * 0.4 * t))

        env = 1.0
        if i < fade_samples:
            env = i / float(fade_samples)
        elif i > total_samples - fade_samples:
            env = (total_samples - i) / float(fade_samples)

        samples.append(s_trem * env)

    write_wav_samples_16bit(samples, output_path, sample_rate=sample_rate)
    return output_path


def combine_narration_segments(
    narration_files: List[Path],
    pause_between_seconds: float = 0.4,
    sample_rate: int = 24000,
) -> Tuple[List[float], List[Tuple[float, float]]]:
    """Concatenate narration files with quiet pauses in pure Python."""
    combined_samples: List[float] = []
    speech_intervals: List[Tuple[float, float]] = []
    pause_samples = [0.0] * int(pause_between_seconds * sample_rate)

    for idx, f in enumerate(narration_files):
        samples, _ = read_wav_samples_mono(f, target_sample_rate=sample_rate)
        start_sec = len(combined_samples) / float(sample_rate)
        combined_samples.extend(samples)
        end_sec = len(combined_samples) / float(sample_rate)
        speech_intervals.append((start_sec, end_sec))

        if idx < len(narration_files) - 1:
            combined_samples.extend(pause_samples)

    return combined_samples, speech_intervals


def apply_audio_ducking(
    music_samples: List[float],
    speech_intervals: List[Tuple[float, float]],
    sample_rate: int = 24000,
    ambient_volume: float = 0.22,
    ducked_volume: float = 0.06,
    attack_ms: float = 80.0,
    release_ms: float = 400.0,
    ramp_duration_seconds: Optional[float] = None,
) -> List[float]:
    """Apply smooth gain ducking to music during speech in pure Python."""
    total_samples = len(music_samples)
    if ramp_duration_seconds is not None:
        attack_samples = int(ramp_duration_seconds * sample_rate)
        release_samples = int(ramp_duration_seconds * sample_rate)
    else:
        attack_samples = int(attack_ms * sample_rate / 1000.0)
        release_samples = int(release_ms * sample_rate / 1000.0)

    is_speech = [False] * total_samples
    for start_s, end_s in speech_intervals:
        s_idx = max(0, min(total_samples, int(start_s * sample_rate)))
        e_idx = max(0, min(total_samples, int(end_s * sample_rate)))
        for i in range(s_idx, e_idx):
            is_speech[i] = True

    envelope: List[float] = []
    current_vol = ambient_volume
    attack_step = (ambient_volume - ducked_volume) / max(1, attack_samples)
    release_step = (ambient_volume - ducked_volume) / max(1, release_samples)

    for i in range(total_samples):
        if is_speech[i]:
            current_vol = max(ducked_volume, current_vol - attack_step)
        else:
            current_vol = min(ambient_volume, current_vol + release_step)
        envelope.append(current_vol)

    return [music_samples[i] * envelope[i] for i in range(total_samples)]


def mix_radio_cut_audio(
    narration_files: List[Path],
    music_path: Optional[Path],
    output_audio_path: Path,
    sample_rate: int = 24000,
    ambient_music_volume: float = 0.22,
    ducked_music_volume: float = 0.06,
    lead_in_seconds: float = 0.0,
    pause_between_seconds: float = 0.4,
    lead_out_seconds: float = 1.5,
) -> Tuple[Path, float]:
    """Mix concatenated narration with ducked placeholder music into a master WAV file."""
    output_audio_path.parent.mkdir(parents=True, exist_ok=True)

    raw_narration, raw_intervals = combine_narration_segments(
        narration_files,
        pause_between_seconds=pause_between_seconds,
        sample_rate=sample_rate,
    )

    lead_in_samples = [0.0] * int(lead_in_seconds * sample_rate)
    lead_out_samples = [0.0] * int(lead_out_seconds * sample_rate)

    full_narration = lead_in_samples + raw_narration + lead_out_samples
    adjusted_intervals = [(s + lead_in_seconds, e + lead_in_seconds) for (s, e) in raw_intervals]

    total_samples = len(full_narration)
    total_duration = total_samples / float(sample_rate)

    if music_path and music_path.exists():
        raw_music, _ = read_wav_samples_mono(music_path, target_sample_rate=sample_rate)
        if len(raw_music) < total_samples:
            repeats = (total_samples // len(raw_music)) + 1
            music_samples = (raw_music * repeats)[:total_samples]
        else:
            music_samples = raw_music[:total_samples]
    else:
        logger.info("[MUSIC] No custom music file provided; generating synthetic placeholder drone.")
        synth_path = output_audio_path.parent / "temp_synthetic_music.wav"
        generate_synthetic_placeholder_music(total_duration, synth_path, sample_rate=sample_rate)
        music_samples, _ = read_wav_samples_mono(synth_path, target_sample_rate=sample_rate)
        music_samples = music_samples[:total_samples]
        if synth_path.exists():
            synth_path.unlink(missing_ok=True)

    ducked_music = apply_audio_ducking(
        music_samples=music_samples,
        speech_intervals=adjusted_intervals,
        sample_rate=sample_rate,
        ambient_volume=ambient_music_volume,
        ducked_volume=ducked_music_volume,
    )

    mixed_samples: List[float] = []
    for i in range(total_samples):
        mixed_samples.append(full_narration[i] * 1.0 + ducked_music[i])

    write_wav_samples_16bit(mixed_samples, output_audio_path, sample_rate=sample_rate)
    logger.info("[AUDIO] Master mixed radio cut audio written to: %s (%0.2fs)", output_audio_path, total_duration)
    return output_audio_path, total_duration


def find_ffmpeg() -> Optional[str]:
    """Find FFmpeg binary checking PATH, environment, and common installations."""
    # 1. PATH lookup via shutil.which
    found = shutil.which("ffmpeg")
    if found:
        return found

    # 2. FFMPEG_PATH env var
    env_p = os.environ.get("FFMPEG_PATH")
    if env_p and Path(env_p).exists():
        return env_p

    # 3. Known WinGet package paths
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    if local_appdata:
        packages_dir = Path(local_appdata) / "Microsoft" / "WinGet" / "Packages"
        if packages_dir.exists():
            for p in packages_dir.glob("**/ffmpeg.exe"):
                if p.exists():
                    return str(p)

    return None


def build_ffmpeg_video_command(
    audio_path: Path,
    subtitle_path: Optional[Path],
    output_mp4_path: Path,
    duration_seconds: float,
    resolution: str = "1920x1080",
    fps: int = 24,
    ffmpeg_bin: str = "ffmpeg",
    subtitle_mode: str = "burn_in",  # "burn_in" | "soft" | "none"
) -> List[str]:
    """Construct FFmpeg command supporting both burned-in and soft subtitles."""
    cmd = [
        ffmpeg_bin,
        "-y",
        "-f", "lavfi",
        "-i", f"color=c=black:s={resolution}:r={fps}:d={duration_seconds:.3f}",
        "-i", str(audio_path),
    ]

    if subtitle_path and subtitle_path.exists():
        if subtitle_mode == "soft":
            # Soft subtitles embedded in MP4 container using mov_text
            cmd.extend([
                "-i", str(subtitle_path),
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "192k",
                "-c:s", "mov_text",
                "-metadata:s:s:0", "language=eng",
                "-shortest",
                str(output_mp4_path),
            ])
            return cmd
        elif subtitle_mode == "burn_in":
            # Burned in subtitles via video filter (requires libass)
            sub_escaped = str(subtitle_path).replace("\\", "/").replace(":", "\\:")
            cmd.extend([
                "-vf", f"subtitles='{sub_escaped}':force_style='FontSize=22,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=3,MarginV=40'",
            ])

    cmd.extend([
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        str(output_mp4_path),
    ])
    return cmd


def assemble_radio_cut(
    storyboard_path: Optional[Path | str] = None,
    narration_dir: Optional[Path | str] = None,
    subtitle_path: Optional[Path | str] = None,
    music_path: Optional[Path | str] = None,
    output_mp4_path: Optional[Path | str] = None,
    output_master_wav: Optional[Path | str] = None,
    runs_log_path: Optional[Path | str] = None,
    subtitle_mode: str = "burn_in",  # "burn_in" | "soft" | "none"
    resolution: str = "1920x1080",
    fps: int = 24,
) -> Dict[str, Any]:
    """Main Radio Cut assembly workflow."""
    t0 = datetime.now(timezone.utc)
    story_file = Path(storyboard_path) if storyboard_path else PROJECT_ROOT / "storyboard.json"
    if story_file.resolve() == (PROJECT_ROOT / "storyboard.json").resolve():
        validate_or_exit(story_file)

    with open(story_file, "r", encoding="utf-8") as f:
        storyboard = json.load(f)

    # Locate narration files
    if narration_dir:
        narr_dir = Path(narration_dir)
    else:
        narr_dir = PROJECT_ROOT / "outputs" / "narration"
        if not narr_dir.exists() or len(list(narr_dir.glob("*.wav"))) == 0:
            narr_dir = PROJECT_ROOT / "assets" / "audio" / "narration"

    shots = storyboard.get("shots", [])
    total_scenes = len(shots)
    if storyboard.get("end_card"):
        total_scenes += 1

    narration_files: List[Path] = []
    for idx in range(1, total_scenes + 1):
        f = narr_dir / f"scene_{idx:02d}.wav"
        if not f.exists():
            raise FileNotFoundError(
                f"Required narration segment '{f.name}' not found in {narr_dir}. "
                f"Please run 'python pipeline/narration/generate_tts.py' first."
            )
        narration_files.append(f)

    # Subtitle file
    sub_srt = Path(subtitle_path) if subtitle_path else PROJECT_ROOT / "outputs" / "radio_cut_v1.en.srt"
    if not sub_srt.exists():
        export_subtitles(
            storyboard_path=story_file,
            output_srt_path=sub_srt,
            audio_dir=narr_dir,
            log_to_runs=False,
        )

    # Master audio path
    master_wav = Path(output_master_wav) if output_master_wav else PROJECT_ROOT / "outputs" / "radio_cut_v1_audio.wav"
    mp4_out = Path(output_mp4_path) if output_mp4_path else PROJECT_ROOT / "outputs" / "radio_cut_v1.mp4"

    # Step 1: Pure-Python audio mix and ducking
    mixed_wav, total_duration = mix_radio_cut_audio(
        narration_files=narration_files,
        music_path=Path(music_path) if music_path else None,
        output_audio_path=master_wav,
    )

    # Step 2: Check FFmpeg availability
    ffmpeg_bin = find_ffmpeg()
    latency = (datetime.now(timezone.utc) - t0).total_seconds()

    if not ffmpeg_bin:
        logger.warning(
            "\n[FFMPEG NOT FOUND] FFmpeg is not installed on PATH or system.\n"
            "To enable MP4 video rendering, please install FFmpeg:\n"
            "  Windows: winget install Gyan.FFmpeg\n"
            "  macOS:   brew install ffmpeg\n"
            "  Ubuntu:  sudo apt install ffmpeg\n"
            "Master mixed audio successfully written to: %s (%0.2fs)\n"
            "English subtitles successfully written to:  %s\n",
            master_wav, total_duration, sub_srt
        )
        log_call(
            stage="assemble",
            model=None,
            params={
                "output_audio": str(master_wav),
                "output_srt": str(sub_srt),
                "duration_seconds": total_duration,
                "segments": len(narration_files),
            },
            seed=None,
            latency_s=latency,
            cost_usd=0.0,
            status="ok_fallback_wav",
            runs_file=runs_log_path,
        )
        return {
            "status": "ok_fallback_wav",
            "audio_master": str(master_wav),
            "video_path": None,
            "subtitles_path": str(sub_srt),
            "duration_seconds": total_duration,
        }

    # Step 3: FFmpeg rendering
    logger.info("[FFMPEG] Found FFmpeg at '%s'. Rendering %s MP4...", ffmpeg_bin, subtitle_mode)
    cmd = build_ffmpeg_video_command(
        audio_path=master_wav,
        subtitle_path=sub_srt if sub_srt.exists() else None,
        output_mp4_path=mp4_out,
        duration_seconds=total_duration,
        resolution=resolution,
        fps=fps,
        ffmpeg_bin=ffmpeg_bin,
        subtitle_mode=subtitle_mode,
    )

    mp4_out.parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        logger.error("[FFMPEG ERROR] Rendering failed: %s", res.stderr[:300])
        raise RuntimeError(f"FFmpeg video encoding failed: {res.stderr[:300]}")

    latency = (datetime.now(timezone.utc) - t0).total_seconds()
    logger.info("[SUCCESS] Rendered radio cut MP4: %s (%0.2fs)", mp4_out, total_duration)

    log_call(
        stage="assemble",
        model="ffmpeg",
        params={
            "output_mp4": str(mp4_out),
            "output_audio": str(master_wav),
            "duration_seconds": total_duration,
            "subtitle_mode": subtitle_mode,
            "resolution": resolution,
            "fps": fps,
        },
        seed=None,
        latency_s=latency,
        cost_usd=0.0,
        status="ok_mp4",
        runs_file=runs_log_path,
    )

    return {
        "status": "ok_mp4",
        "audio_master": str(master_wav),
        "video_path": str(mp4_out),
        "subtitles_path": str(sub_srt),
        "duration_seconds": total_duration,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Assemble Radio Cut (Audio master + black MP4 with subtitles)")
    parser.add_argument("--storyboard", default=None, help="Path to storyboard.json")
    parser.add_argument("--narration-dir", default=None, help="Directory containing narration WAV files")
    parser.add_argument("--music", default=None, help="Optional background music WAV file")
    parser.add_argument("--subtitles", default=None, help="Optional SRT subtitle file")
    parser.add_argument("--subtitle-mode", choices=["burn_in", "soft", "none"], default="burn_in",
                        help="Subtitle integration method in MP4")
    parser.add_argument("--output-mp4", default=None, help="Path to output MP4 file")
    parser.add_argument("--output-wav", default=None, help="Path to output master audio WAV")
    args = parser.parse_args()

    res = assemble_radio_cut(
        storyboard_path=args.storyboard,
        narration_dir=args.narration_dir,
        subtitle_path=args.subtitles,
        music_path=args.music,
        output_mp4_path=args.output_mp4,
        output_master_wav=args.output_wav,
        subtitle_mode=args.subtitle_mode,
    )

    print("\n=== Radio Cut Assembly Summary ===")
    print(f"Status:         {res['status']}")
    print(f"Master Audio:   {res['audio_master']}")
    print(f"MP4 Video:      {res.get('video_path')}")
    print(f"Total Duration: {res['duration_seconds']:.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
