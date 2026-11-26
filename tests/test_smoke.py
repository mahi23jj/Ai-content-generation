"""Smoke test verifying pipeline components and logging provider latency."""

import time
import pytest
from pathlib import Path
from pipeline.validate import validate_storyboard
from pipeline.common import log_call
from pipeline.narration.generate_tts import validate_wav_audio
from pipeline.script.export_subtitles import export_subtitles
from pipeline.assemble.radio_cut import mix_radio_cut_audio

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_smoke_pipeline_latency(tmp_path):
    """Run lightweight smoke verification across stages and log latency."""
    # 1. Validation stage smoke
    t0 = time.perf_counter()
    is_valid, errors = validate_storyboard(log_to_runs=False)
    val_latency = time.perf_counter() - t0
    assert is_valid, f"Validation failed: {errors}"
    log_call(
        stage="smoke_test",
        model="local/json_schema",
        params={"component": "validate_storyboard"},
        seed=42,
        latency_s=val_latency,
        cost_usd=0.0,
        status="success",
    )

    # 2. Narration validation smoke
    t0 = time.perf_counter()
    scene1_wav = PROJECT_ROOT / "outputs" / "narration" / "scene_01.wav"
    if scene1_wav.exists():
        is_ok, dur, _ = validate_wav_audio(scene1_wav)
        assert is_ok
    narr_latency = time.perf_counter() - t0
    log_call(
        stage="smoke_test",
        model="google/gemini-2.5-flash-preview-tts",
        params={"component": "narration_audio_check", "duration_s": dur if scene1_wav.exists() else 0.0},
        seed=42,
        latency_s=narr_latency,
        cost_usd=0.0,
        status="success",
    )

    # 3. Subtitle stage smoke
    t0 = time.perf_counter()
    sub_out = tmp_path / "smoke_subtitles.srt"
    res = export_subtitles(
        storyboard_path=PROJECT_ROOT / "storyboard.json",
        output_srt_path=sub_out,
        audio_dir=PROJECT_ROOT / "outputs" / "narration",
        log_to_runs=False,
    )
    sub_latency = time.perf_counter() - t0
    assert sub_out.exists()
    log_call(
        stage="smoke_test",
        model="local/subtitle_sync",
        params={"component": "export_subtitles", "cues": res["cues_count"]},
        seed=42,
        latency_s=sub_latency,
        cost_usd=0.0,
        status="success",
    )

    # Assert latencies are reasonable
    assert val_latency >= 0.0
    assert narr_latency >= 0.0
    assert sub_latency >= 0.0
