"""Tests for pipeline/script/export_subtitles.py."""

from __future__ import annotations

import io
import json
import wave
from pathlib import Path

import pytest

from pipeline.script.export_subtitles import (
    calculate_subtitle_timings,
    export_srt,
    export_vtt,
    format_srt_timestamp,
    format_vtt_timestamp,
    generate_subtitles,
)


def create_dummy_wav(path: Path, duration_seconds: float, sample_rate: int = 24000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        n_frames = int(duration_seconds * sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)


@pytest.fixture
def sample_storyboard(tmp_path: Path) -> Path:
    sb_data = {
        "shots": [
            {
                "id": "scene_01",
                "duration_s": 8,
                "narration": "ይህ የአማርኛ ንባብ ነው።",
                "subtitles_en": ["This is the first English subtitle."],
            },
            {
                "id": "scene_02",
                "duration_s": 10,
                "narration": "ሁለተኛው የአማርኛ ንባብ።",
                "subtitles_en": ["This is the second English subtitle."],
            },
        ],
        "end_card": {
            "duration_s": 4,
            "text_amharic": "መሠረተ ትምህርት — ማንበብና መጻፍ ለሕይወት።",
            "text_english": "Meserete Timihirt — Reading and writing for life.",
            "subtitles_en": ["Meserete Timihirt — Reading and writing\nfor life."],
        },
    }
    sb_path = tmp_path / "storyboard.json"
    sb_path.write_text(json.dumps(sb_data, ensure_ascii=False), encoding="utf-8")
    return sb_path


def test_reads_english_subtitle_not_amharic(sample_storyboard: Path):
    """Verify English subtitle field is read and Amharic narration is never used in subtitles."""
    with open(sample_storyboard, "r", encoding="utf-8") as f:
        data = json.load(f)

    cues, _ = calculate_subtitle_timings(data, use_planned_only=True)
    assert len(cues) == 3

    assert cues[0].text == "This is the first English subtitle."
    assert "ይህ" not in cues[0].text

    assert cues[1].text == "This is the second English subtitle."
    assert "ሁለተኛው" not in cues[1].text

    assert "Meserete Timihirt — Reading and writing" in cues[2].text
    assert "for life." in cues[2].text
    assert "መሠረተ" not in cues[2].text


def test_valid_srt_and_vtt_format(sample_storyboard: Path):
    """Verify valid SRT and VTT structure and timestamp formatting."""
    with open(sample_storyboard, "r", encoding="utf-8") as f:
        data = json.load(f)

    cues, _ = calculate_subtitle_timings(data, use_planned_only=True)

    srt_out = export_srt(cues)
    vtt_out = export_vtt(cues)

    # Check SRT
    assert "1\n00:00:00,000 --> 00:00:08,000\nThis is the first English subtitle." in srt_out
    assert "2\n00:00:08,000 --> 00:00:18,000\nThis is the second English subtitle." in srt_out
    assert "3\n00:00:18,000 --> 00:00:22,000\nMeserete Timihirt — Reading and writing\nfor life." in srt_out

    # Check VTT
    assert vtt_out.startswith("WEBVTT\n")
    assert "1\n00:00:00.000 --> 00:00:08.000\nThis is the first English subtitle." in vtt_out
    assert "2\n00:00:08.000 --> 00:00:18.000\nThis is the second English subtitle." in vtt_out
    assert "3\n00:00:18.000 --> 00:00:22.000\nMeserete Timihirt — Reading and writing\nfor life." in vtt_out


def test_cumulative_non_overlapping_timestamps(sample_storyboard: Path):
    """Verify that subtitle blocks are strictly sequential and do not overlap."""
    with open(sample_storyboard, "r", encoding="utf-8") as f:
        data = json.load(f)

    cues, _ = calculate_subtitle_timings(data, use_planned_only=True)

    assert cues[0].start_seconds == 0.0
    for i in range(len(cues) - 1):
        assert cues[i].end_seconds <= cues[i + 1].start_seconds


def test_audio_synchronization_overrides_planned_durations(tmp_path: Path, sample_storyboard: Path):
    """Verify actual audio files dynamically adjust subtitle cue durations."""
    audio_dir = tmp_path / "audio"
    # scene_01 planned is 8s; provide actual audio of 6.5s
    create_dummy_wav(audio_dir / "scene_01.wav", duration_seconds=6.5)
    # scene_02 planned is 10s; provide actual audio of 12.0s
    create_dummy_wav(audio_dir / "scene_02.wav", duration_seconds=12.0)

    with open(sample_storyboard, "r", encoding="utf-8") as f:
        data = json.load(f)

    cues, notes = calculate_subtitle_timings(data, audio_dir=audio_dir, use_planned_only=False)

    assert cues[0].start_seconds == 0.0
    assert cues[0].end_seconds == pytest.approx(6.5, rel=1e-2)
    assert cues[0].duration_source == "actual_audio"

    # With 0.4s pause between scenes:
    assert cues[1].start_seconds == pytest.approx(6.9, rel=1e-2)
    assert cues[1].end_seconds == pytest.approx(18.9, rel=1e-2)
    assert cues[1].duration_source == "actual_audio"

    assert any("planned=8.00s, actual=6.50s" in n for n in notes)


def test_handles_missing_subtitle_or_invalid_duration(tmp_path: Path):
    """Verify handling when subtitle text is blank or duration is 0."""
    sb_data = {
        "shots": [
            {"id": "scene_01", "duration_s": 0, "narration": "...", "subtitles_en": [""]},
            {"id": "scene_02", "duration_s": 5, "narration": "...", "subtitles_en": ["Valid."]},
        ]
    }
    cues, _ = calculate_subtitle_timings(sb_data, use_planned_only=True)
    assert len(cues) == 2
    assert cues[0].text == ""
    assert cues[1].text == "Valid."
    assert cues[1].end_seconds == 5.0
