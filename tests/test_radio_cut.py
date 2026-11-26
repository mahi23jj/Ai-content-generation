"""Tests for pipeline/assemble/radio_cut.py."""

from __future__ import annotations

import io
import json
import math
import wave
from pathlib import Path

import pytest

from pipeline.assemble.radio_cut import (
    apply_audio_ducking,
    assemble_radio_cut,
    build_ffmpeg_video_command,
    combine_narration_segments,
    generate_synthetic_placeholder_music,
    mix_radio_cut_audio,
    read_wav_samples_mono,
    write_wav_samples_16bit,
)


def create_tone_wav(
    path: Path,
    duration_seconds: float,
    freq: float = 440.0,
    sample_rate: int = 24000,
    volume: float = 0.5,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = int(duration_seconds * sample_rate)
    samples = [volume * math.sin(2.0 * math.pi * freq * (i / sample_rate)) for i in range(n_frames)]
    write_wav_samples_16bit(samples, path, sample_rate=sample_rate)


@pytest.fixture
def mock_narration_dir(tmp_path: Path) -> Path:
    narr_dir = tmp_path / "narration"
    for idx in range(1, 8):
        create_tone_wav(
            narr_dir / f"scene_{idx:02d}.wav",
            duration_seconds=1.0,
            freq=300.0 + idx * 50.0,
        )
    return narr_dir


@pytest.fixture
def sample_storyboard(tmp_path: Path) -> Path:
    sb_data = {
        "shots": [
            {"id": f"scene_{i:02d}", "duration_seconds": 2} for i in range(1, 7)
        ],
        "end_card": {"duration_seconds": 2},
    }
    sb_file = tmp_path / "storyboard.json"
    sb_file.write_text(json.dumps(sb_data), encoding="utf-8")
    return sb_file


def test_combines_narration_in_correct_order(mock_narration_dir: Path):
    """Verify narration segments are concatenated in chronological order."""
    files = [mock_narration_dir / f"scene_{i:02d}.wav" for i in range(1, 4)]
    samples, intervals = combine_narration_segments(files, pause_between_seconds=0.2, sample_rate=24000)

    # 3 segments of 1.0s + 2 pauses of 0.2s = 3.4s
    expected_duration = 3.0 + 0.4
    actual_duration = len(samples) / 24000.0
    assert actual_duration == pytest.approx(expected_duration, rel=1e-2)
    assert len(intervals) == 3
    assert intervals[0] == (0.0, 1.0)
    assert intervals[1][0] == pytest.approx(1.2, rel=1e-2)


def test_audio_ducking_attenuates_music_during_speech():
    """Verify ducking attenuates music volume during speech intervals and recovers during pauses."""
    sr = 24000
    # 4 seconds of constant unit music
    music_samples = [1.0] * (4 * sr)
    # Speech active from 1.0s to 3.0s
    speech_intervals = [(1.0, 3.0)]

    ducked = apply_audio_ducking(
        music_samples=music_samples,
        speech_intervals=speech_intervals,
        sample_rate=sr,
        ambient_volume=0.30,
        ducked_volume=0.05,
        ramp_duration_seconds=0.2,
    )

    # At t = 0.5s (before speech), music should be near ambient_volume (0.30)
    idx_before = int(0.5 * sr)
    assert ducked[idx_before] == pytest.approx(0.30, abs=0.02)

    # At t = 2.0s (mid speech), music should be ducked down to ~0.05
    idx_mid = int(2.0 * sr)
    assert ducked[idx_mid] == pytest.approx(0.05, abs=0.02)

    # At t = 3.8s (after speech recovery), music should rise back toward ambient_volume
    idx_after = int(3.8 * sr)
    assert ducked[idx_after] > 0.20


def test_mix_radio_cut_audio_produces_valid_wav(tmp_path: Path, mock_narration_dir: Path):
    """Verify mix_radio_cut_audio outputs a valid, playable WAV file with correct duration."""
    files = [mock_narration_dir / f"scene_{i:02d}.wav" for i in range(1, 8)]
    out_wav = tmp_path / "master_audio.wav"

    out_path, duration = mix_radio_cut_audio(
        narration_files=files,
        music_path=None,  # triggers synthetic acoustic music generator
        output_audio_path=out_wav,
        sample_rate=24000,
        lead_in_seconds=0.5,
        lead_out_seconds=1.0,
    )

    assert out_path.exists()
    assert out_path.stat().st_size > 0

    with wave.open(str(out_path), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 24000
        nframes = wf.getnframes()
        dur_from_frames = nframes / 24000.0
        assert dur_from_frames == pytest.approx(duration, rel=1e-2)


def test_ffmpeg_command_construction(tmp_path: Path):
    """Verify build_ffmpeg_video_command generates valid syntax."""
    audio_path = tmp_path / "audio.wav"
    sub_path = tmp_path / "subs.srt"
    sub_path.write_text("1\n00:00:00,000 --> 00:00:05,000\nTest\n", encoding="utf-8")
    mp4_path = tmp_path / "output.mp4"

    cmd = build_ffmpeg_video_command(
        audio_path=audio_path,
        subtitle_path=sub_path,
        output_mp4_path=mp4_path,
        duration_seconds=75.5,
        resolution="1920x1080",
        fps=24,
        ffmpeg_bin="ffmpeg",
    )

    cmd_str = " ".join(cmd)
    assert "color=c=black:s=1920x1080:r=24:d=75.500" in cmd_str
    assert "subtitles=" in cmd_str
    assert "libx264" in cmd_str
    assert str(mp4_path) in cmd_str


def test_missing_narration_file_raises_error(tmp_path: Path, sample_storyboard: Path):
    """Verify FileNotFoundError when required narration segment is missing."""
    empty_dir = tmp_path / "empty_narration"
    empty_dir.mkdir()

    with pytest.raises(FileNotFoundError, match="Required narration segment"):
        assemble_radio_cut(
            storyboard_path=sample_storyboard,
            narration_dir=empty_dir,
            output_mp4_path=tmp_path / "out.mp4",
        )


def test_synthetic_placeholder_music_generation(tmp_path: Path):
    """Verify synthetic placeholder music produces a valid non-silent audio track."""
    out_music = tmp_path / "synthetic_music.wav"
    generate_synthetic_placeholder_music(duration_seconds=5.0, output_path=out_music, sample_rate=24000)

    assert out_music.exists()
    samples, rate = read_wav_samples_mono(out_music, target_sample_rate=24000)
    assert rate == 24000
    assert len(samples) == 24000 * 5
    # Ensure not all zeroes
    max_val = max(abs(s) for s in samples)
    assert max_val > 0.05
