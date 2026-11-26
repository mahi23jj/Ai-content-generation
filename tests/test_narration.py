"""Tests for pipeline/narration/generate_tts.py.

All tests use mocked API calls and synthetic audio to ensure zero network requests
and zero real API keys are required.
"""

from __future__ import annotations

import io
import json
import os
import wave
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from pipeline.narration.generate_tts import (
    call_gemini_tts_api,
    extract_narration_segments,
    generate_narration,
    get_api_key,
    main,
    validate_wav_audio,
)


def create_dummy_wav_bytes(duration_seconds: float = 1.0, sample_rate: int = 24000) -> bytes:
    """Generate dummy 16-bit mono PCM WAV bytes in memory."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        # Write dummy zero bytes
        n_frames = int(duration_seconds * sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)
    return buf.getvalue()


@pytest.fixture
def sample_storyboard(tmp_path: Path) -> Path:
    sb_data = {
        "shots": [
            {"id": "scene_01", "narration": "ይህ ታሪክ የመጀመሪያው ነው።", "duration_s": 5},
            {"id": "scene_02", "narration": "ይህ ሁለተኛው ትዕይንት ነው።", "duration_s": 6},
            {"id": "scene_03", "narration": "ሦስተኛው ትዕይንት ነው።", "duration_s": 7},
            {"id": "scene_04", "narration": "አራተኛው ክፍል ነው።", "duration_s": 8},
            {"id": "scene_05", "narration": "አምስተኛው ክፍል ነው።", "duration_s": 9},
            {"id": "scene_06", "narration": "ስድስተኛው ክፍል ነው።", "duration_s": 10},
        ],
        "end_card": {
            "duration_s": 4,
            "text_amharic": "መሠረተ ትምህርት ለሁሉም።",
        },
    }
    sb_path = tmp_path / "storyboard.json"
    with open(sb_path, "w", encoding="utf-8") as f:
        json.dump(sb_data, f, ensure_ascii=False)
    return sb_path


def test_extract_all_seven_narration_segments_verbatim(sample_storyboard: Path):
    """Verify all 7 segments are extracted and Amharic strings are preserved verbatim."""
    with open(sample_storyboard, "r", encoding="utf-8") as f:
        data = json.load(f)

    segments = extract_narration_segments(data)
    assert len(segments) == 7

    assert segments[0]["scene_id"] == "scene_01"
    assert segments[0]["filename"] == "scene_01.wav"
    assert segments[0]["amharic_text"] == "ይህ ታሪክ የመጀመሪያው ነው።"

    assert segments[5]["scene_id"] == "scene_06"
    assert segments[5]["filename"] == "scene_06.wav"
    assert segments[5]["amharic_text"] == "ስድስተኛው ክፍል ነው።"

    # 7th is end_card
    assert segments[6]["scene_id"] == "scene_07"
    assert segments[6]["filename"] == "scene_07.wav"
    assert segments[6]["amharic_text"] == "መሠረተ ትምህርት ለሁሉም።"
    assert segments[6]["is_end_card"] is True


def test_missing_api_key_raises_clear_error(monkeypatch):
    """Verify ValueError is raised if GEMINI_API_KEY is not set."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY environment variable is not set"):
        get_api_key()


def test_generate_narration_with_mocked_api(tmp_path: Path, sample_storyboard: Path):
    """Verify all 7 narration files are created and validated without real API calls."""
    out_dir = tmp_path / "narration"
    runs_log = tmp_path / "runs.jsonl"

    fake_wav = create_dummy_wav_bytes(duration_seconds=2.0)

    with patch("pipeline.narration.generate_tts.call_gemini_tts_api", return_value=fake_wav) as mock_api:
        results = generate_narration(
            storyboard_path=sample_storyboard,
            output_dir=out_dir,
            api_key="mocked_fake_key_12345",
            runs_log_path=runs_log,
        )

        assert mock_api.call_count == 7
        assert len(results["generated"]) == 7
        assert len(results["failed"]) == 0

        # Check files exist on disk
        for idx in range(1, 8):
            fpath = out_dir / f"scene_{idx:02d}.wav"
            assert fpath.exists()
            is_valid, duration, meta = validate_wav_audio(fpath)
            assert is_valid is True
            assert duration == pytest.approx(2.0, rel=1e-2)

        # Check runs.jsonl logged
        assert runs_log.exists()
        lines = [json.loads(line) for line in runs_log.read_text(encoding="utf-8").strip().splitlines()]
        assert len(lines) == 7
        # Ensure API key is NEVER in logs
        assert "mocked_fake_key_12345" not in runs_log.read_text(encoding="utf-8")


def test_skips_successful_cached_generations(tmp_path: Path, sample_storyboard: Path):
    """Verify that existing valid audio files are skipped and not re-fetched."""
    out_dir = tmp_path / "narration"
    out_dir.mkdir(parents=True)

    # Pre-populate scene_01.wav
    valid_wav = create_dummy_wav_bytes(duration_seconds=3.0)
    (out_dir / "scene_01.wav").write_bytes(valid_wav)

    with patch("pipeline.narration.generate_tts.call_gemini_tts_api", return_value=valid_wav) as mock_api:
        results = generate_narration(
            storyboard_path=sample_storyboard,
            output_dir=out_dir,
            api_key="mocked_fake_key",
            force=False,
        )

        # scene_01 was cached, remaining 6 generated
        assert mock_api.call_count == 6
        assert len(results["cached"]) == 1
        assert results["cached"][0]["scene_id"] == "scene_01"
        assert len(results["generated"]) == 6


def test_regenerates_single_scene_with_filter(tmp_path: Path, sample_storyboard: Path):
    """Verify --scene scene_03 generates only scene_03."""
    out_dir = tmp_path / "narration"
    valid_wav = create_dummy_wav_bytes(duration_seconds=1.5)

    with patch("pipeline.narration.generate_tts.call_gemini_tts_api", return_value=valid_wav) as mock_api:
        results = generate_narration(
            storyboard_path=sample_storyboard,
            output_dir=out_dir,
            scene_filter="scene_03",
            api_key="mocked_fake_key",
        )

        assert mock_api.call_count == 1
        assert len(results["generated"]) == 1
        assert results["generated"][0]["scene_id"] == "scene_03"
        assert (out_dir / "scene_03.wav").exists()
        assert not (out_dir / "scene_01.wav").exists()


def test_api_failure_and_timeout_handling(tmp_path: Path, sample_storyboard: Path):
    """Verify graceful error reporting when API times out or fails."""
    out_dir = tmp_path / "narration"
    runs_log = tmp_path / "runs.jsonl"

    with patch(
        "pipeline.narration.generate_tts.call_gemini_tts_api",
        side_effect=TimeoutError("Request timed out after 30s"),
    ):
        results = generate_narration(
            storyboard_path=sample_storyboard,
            output_dir=out_dir,
            scene_filter="scene_01",
            api_key="mocked_secret_key",
            runs_log_path=runs_log,
        )

        assert len(results["failed"]) == 1
        assert "timed out" in results["failed"][0]["error"]

        # Ensure runs.jsonl logs failed status and NO secrets
        content = runs_log.read_text(encoding="utf-8")
        assert "failed" in content
        assert "mocked_secret_key" not in content


def test_does_not_back_off_after_final_attempt(
    tmp_path: Path, sample_storyboard: Path
):
    with patch(
        "pipeline.narration.generate_tts.call_gemini_tts_api",
        side_effect=TimeoutError("Request timed out after 30s"),
    ), patch("pipeline.narration.generate_tts.time.sleep") as mock_sleep:
        results = generate_narration(
            storyboard_path=sample_storyboard,
            output_dir=tmp_path / "narration",
            scene_filter="scene_01",
            api_key="mocked_fake_key",
            max_retries=1,
        )

    assert len(results["failed"]) == 1
    mock_sleep.assert_not_called()


def test_main_handles_user_interrupt(monkeypatch, caplog):
    monkeypatch.setattr("sys.argv", ["generate_tts.py"])
    with patch(
        "pipeline.narration.generate_tts.generate_narration",
        side_effect=KeyboardInterrupt,
    ):
        assert main() == 130

    assert "interrupted" in caplog.text.lower()


def test_audio_validation_on_corrupt_file(tmp_path: Path):
    """Verify validate_wav_audio rejects corrupt and empty files."""
    empty_file = tmp_path / "empty.wav"
    empty_file.write_bytes(b"")
    is_valid, dur, meta = validate_wav_audio(empty_file)
    assert is_valid is False
    assert "empty" in meta["error"].lower()

    corrupt_file = tmp_path / "corrupt.wav"
    corrupt_file.write_bytes(b"NOT_A_WAV_FILE_CONTENT")
    is_valid, dur, meta = validate_wav_audio(corrupt_file)
    assert is_valid is False
    assert "invalid" in meta["error"].lower()
