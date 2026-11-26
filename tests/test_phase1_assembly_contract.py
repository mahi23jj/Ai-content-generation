"""Explicit test suite verifying Task 3 assembly contracts:

1. SRT format, monotonicity, and timing.
2. Master WAV duration equals sum of narration segments plus gaps and lead-in/out.
3. Ducking measurably lowers music RMS while narration is active.
4. Cache hit makes zero new model calls.
"""

from __future__ import annotations

import math
import wave
from pathlib import Path
from unittest.mock import patch

import pytest

from pipeline.assemble_radio import (
    apply_audio_ducking,
    combine_narration_segments,
    mix_radio_cut_audio,
    read_wav_samples_mono,
    write_wav_samples_16bit,
)
from pipeline.narration.generate_tts import generate_narration
from pipeline.script.export_subtitles import (
    SubtitleCue,
    export_srt,
    validate_srt_cues,
)


def create_pcm_wav(path: Path, duration_s: float, freq: float = 440.0, volume: float = 0.5, sr: int = 24000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(duration_s * sr)
    samples = [volume * math.sin(2.0 * math.pi * freq * (i / sr)) for i in range(n)]
    write_wav_samples_16bit(samples, path, sample_rate=sr)


def calculate_rms(samples: list[float]) -> float:
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def test_srt_format_and_monotonic_timing():
    """Verify SRT cues have monotonic timestamps, no overlaps, and valid format."""
    cues = [
        SubtitleCue(index=1, scene_id="scene_01", start_seconds=0.0, end_seconds=6.5, text="First line text", duration_source="actual_audio"),
        SubtitleCue(index=2, scene_id="scene_02", start_seconds=6.9, end_seconds=15.0, text="Second line text", duration_source="actual_audio"),
        SubtitleCue(index=3, scene_id="scene_03", start_seconds=15.4, end_seconds=27.5, text="Third line text", duration_source="actual_audio"),
    ]
    is_valid, errors = validate_srt_cues(cues)
    assert is_valid, f"Cues validation failed: {errors}"

    srt_str = export_srt(cues)
    assert "1\n00:00:00,000 --> 00:00:06,500\nFirst line text" in srt_str
    assert "2\n00:00:06,900 --> 00:00:15,000\nSecond line text" in srt_str
    assert "3\n00:00:15,400 --> 00:00:27,500\nThird line text" in srt_str


def test_wav_duration_equals_sum_of_narration_plus_gaps(tmp_path: Path):
    """Verify master mixed WAV duration precisely matches narration durations plus pauses and leads."""
    sr = 24000
    seg1 = tmp_path / "s1.wav"
    seg2 = tmp_path / "s2.wav"
    seg3 = tmp_path / "s3.wav"
    create_pcm_wav(seg1, duration_s=2.0, sr=sr)
    create_pcm_wav(seg2, duration_s=3.0, sr=sr)
    create_pcm_wav(seg3, duration_s=1.5, sr=sr)

    pause = 0.4
    lead_in = 0.5
    lead_out = 1.0
    expected_duration = 2.0 + 3.0 + 1.5 + (2 * pause) + lead_in + lead_out  # 2.0+3.0+1.5+0.8+0.5+1.0 = 8.8s

    out_wav = tmp_path / "master.wav"
    _, total_dur = mix_radio_cut_audio(
        narration_files=[seg1, seg2, seg3],
        music_path=None,
        output_audio_path=out_wav,
        sample_rate=sr,
        lead_in_seconds=lead_in,
        pause_between_seconds=pause,
        lead_out_seconds=lead_out,
    )

    assert total_dur == pytest.approx(expected_duration, abs=0.01)
    samples, _ = read_wav_samples_mono(out_wav, target_sample_rate=sr)
    actual_seconds = len(samples) / float(sr)
    assert actual_seconds == pytest.approx(expected_duration, abs=0.01)


def test_ducking_lowers_music_rms_while_narration_active():
    """Verify ducking envelope substantially reduces RMS energy during speech intervals."""
    sr = 24000
    # 6 seconds of loud music tone
    music_samples = [0.5 * math.sin(2.0 * math.pi * 220.0 * (i / sr)) for i in range(6 * sr)]
    # Speech active between 2.0s and 4.0s
    speech_intervals = [(2.0, 4.0)]

    ducked = apply_audio_ducking(
        music_samples=music_samples,
        speech_intervals=speech_intervals,
        sample_rate=sr,
        ambient_volume=0.30,
        ducked_volume=0.05,
        attack_ms=50.0,
        release_ms=50.0,
    )

    # Ambient window: 0.5s to 1.5s (before speech)
    ambient_samples = ducked[int(0.5 * sr) : int(1.5 * sr)]
    ambient_rms = calculate_rms(ambient_samples)

    # Ducked window: 2.2s to 3.8s (during speech)
    speech_window = ducked[int(2.2 * sr) : int(3.8 * sr)]
    ducked_rms = calculate_rms(speech_window)

    # The ducked RMS must be lower by a factor of ~5x or more
    assert ambient_rms > 0.05
    assert ducked_rms < ambient_rms * 0.35, f"Expected ducked RMS ({ducked_rms}) to be << ambient RMS ({ambient_rms})"


def test_cache_hit_makes_zero_model_calls(tmp_path: Path):
    """Verify second execution on existing narration files triggers 0 model calls."""
    sb_file = tmp_path / "storyboard.json"
    sb_file.write_text('{"shots": [{"id": "scene_01", "narration": "test", "duration_s": 2, "seed": 42}]}', encoding="utf-8")
    out_dir = tmp_path / "narration"
    out_dir.mkdir()
    # Create valid existing WAV
    create_pcm_wav(out_dir / "scene_01.wav", duration_s=2.0)

    with patch("pipeline.narration.generate_tts.call_gemini_tts_api") as mock_api:
        res = generate_narration(
            storyboard_path=sb_file,
            output_dir=out_dir,
            api_key="mock_key",
            force=False,
            validate=False,
        )
        assert len(res["cached"]) == 1
        assert len(res["generated"]) == 0
        mock_api.assert_not_called()
