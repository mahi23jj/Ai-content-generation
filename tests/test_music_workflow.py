"""Unit and Integration Tests for ACE-Step 1.5 Music Generation Workflow.

Tests verify config loading, prompt builder, deterministic cache keys,
audio validation, manifest generation, mocked Kaggle CLI client, result importer,
and human selection without consuming real Kaggle GPU quota or making network calls.
"""

import json
import os
import shutil
import struct
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from pipeline.music.cache import compute_music_cache_key
from pipeline.music.config import MusicWorkflowConfig, load_music_config
from pipeline.music.import_results import import_music_results
from pipeline.music.kaggle_client import KaggleMusicClient, redact_secrets
from pipeline.music.manifest import generate_music_job_manifest, save_manifest
from pipeline.music.prompt_builder import CANDIDATE_VARIATIONS, build_candidate_prompts, load_base_prompt
from pipeline.music.select_candidate import list_candidates, select_music_candidate
from pipeline.music.validate_audio import AudioValidationReport, validate_music_audio


def make_dummy_wav(path: Path, duration_s: float = 81.0, sample_rate: int = 44100, channels: int = 2):
    """Helper to generate a synthetically valid PCM WAV file for tests."""
    num_samples = int(duration_s * sample_rate)
    bytes_per_sample = 2
    block_align = channels * bytes_per_sample
    byte_rate = sample_rate * block_align
    data_size = num_samples * block_align
    chunk_size = 36 + data_size

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        # RIFF header
        f.write(b"RIFF")
        f.write(struct.pack("<I", chunk_size))
        f.write(b"WAVE")
        # fmt chunk
        f.write(b"fmt ")
        f.write(struct.pack("<I", 16))  # Subchunk1Size
        f.write(struct.pack("<H", 1))   # AudioFormat (1=PCM)
        f.write(struct.pack("<H", channels))
        f.write(struct.pack("<I", sample_rate))
        f.write(struct.pack("<I", byte_rate))
        f.write(struct.pack("<H", block_align))
        f.write(struct.pack("<H", 16))  # BitsPerSample
        # data chunk
        f.write(b"data")
        f.write(struct.pack("<I", data_size))
        # Write dummy silence/samples
        f.write(b"\x00" * min(data_size, 4096))
        remaining = data_size - 4096
        if remaining > 0:
            f.seek(chunk_size + 8 - 1)
            f.write(b"\x00")


class TestMusicConfig:
    """Tests for music configuration and credential detection."""

    def test_default_config_loading(self):
        cfg = load_music_config()
        assert cfg.model_name == "ACE-Step-1.5"
        assert cfg.candidate_count == 3
        assert cfg.target_duration_seconds == 81.0
        assert cfg.notebook == "mahletsolomon67/notebook2f6d781851"
        assert cfg.accelerator == "nvidia-tesla-t4-2"
        assert cfg.enable_gpu is True
        assert cfg.enable_internet is True

    def test_credential_detection(self, monkeypatch):
        monkeypatch.setenv("KAGGLE_API_TOKEN", "fake_token_value_12345")
        cfg = load_music_config()
        assert cfg.has_credentials() is True
        assert cfg.auth_type() == "KAGGLE_API_TOKEN"


class TestPromptBuilder:
    """Tests for soundtrack prompt and candidate variation builders."""

    def test_candidate_variations_count_and_seeds(self):
        assert len(CANDIDATE_VARIATIONS) == 3
        seeds = [v["seed"] for v in CANDIDATE_VARIATIONS]
        assert seeds == [71001, 71002, 71003]

    def test_build_candidate_prompts(self, tmp_path):
        prompt_file = tmp_path / "prompt.txt"
        prompt_file.write_text("Test historical score for Ethiopia short film.", encoding="utf-8")
        prompts = build_candidate_prompts(prompt_file)
        assert len(prompts) == 3
        assert prompts[0]["candidate_id"] == "candidate_01"
        assert prompts[0]["seed"] == 71001
        assert "Test historical score" in prompts[0]["full_prompt"]
        assert "Traditional Acoustic Strings" in prompts[0]["variation_title"]


class TestCacheKeys:
    """Tests for deterministic cache key calculation."""

    def test_deterministic_key(self):
        k1 = compute_music_cache_key(
            base_prompt="base",
            candidate_prompt="cand",
            seed=71001,
            model_name="ACE-Step-1.5",
            model_version="1.5",
            duration_s=81.0,
            params={"guidance_scale": 7.0},
        )
        k2 = compute_music_cache_key(
            base_prompt="base",
            candidate_prompt="cand",
            seed=71001,
            model_name="ACE-Step-1.5",
            model_version="1.5",
            duration_s=81.0,
            params={"guidance_scale": 7.0},
        )
        assert k1 == k2
        assert len(k1) == 64

    def test_cache_key_varies_with_seed(self):
        k1 = compute_music_cache_key("b", "c", 71001, "m", "1.5", 81.0, {})
        k2 = compute_music_cache_key("b", "c", 71002, "m", "1.5", 81.0, {})
        assert k1 != k2


class TestAudioValidation:
    """Tests for audio file validation."""

    def test_validate_valid_wav(self, tmp_path):
        wav_path = tmp_path / "valid.wav"
        make_dummy_wav(wav_path, duration_s=81.0, sample_rate=44100)
        report = validate_music_audio(wav_path, min_duration_s=70.0, max_duration_s=90.0)
        assert report.is_valid is True
        assert report.sample_rate == 44100
        assert report.channels == 2
        assert abs(report.duration_s - 81.0) < 0.5
        assert len(report.sha256) == 64

    def test_validate_duration_out_of_bounds(self, tmp_path):
        wav_path = tmp_path / "short.wav"
        make_dummy_wav(wav_path, duration_s=30.0, sample_rate=44100)
        report = validate_music_audio(wav_path, min_duration_s=70.0, max_duration_s=90.0)
        assert report.is_valid is False
        assert any("duration" in e.lower() for e in report.errors)

    def test_validate_nonexistent_and_empty(self, tmp_path):
        assert validate_music_audio(tmp_path / "missing.wav").is_valid is False
        empty = tmp_path / "empty.wav"
        empty.touch()
        assert validate_music_audio(empty).is_valid is False


class TestManifest:
    """Tests for job manifest generation."""

    def test_generate_and_save_manifest(self, tmp_path):
        cfg = load_music_config()
        manifest = generate_music_job_manifest(cfg, job_id="test_job_123")
        assert manifest["job_id"] == "test_job_123"
        assert manifest["candidate_count"] == 3
        assert len(manifest["candidates"]) == 3

        out_path = tmp_path / "test_manifest.json"
        saved = save_manifest(manifest, out_path)
        assert saved.exists()
        with open(saved, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert data["job_id"] == "test_job_123"


class TestKaggleClientMocked:
    """Tests for KaggleMusicClient with mock runner."""

    def test_secret_redaction(self, monkeypatch):
        monkeypatch.setenv("KAGGLE_KEY", "super_secret_kaggle_key_xyz")
        text = "Executing with key super_secret_kaggle_key_xyz and safe flags"
        redacted = redact_secrets(text)
        assert "super_secret_kaggle_key_xyz" not in redacted
        assert "[REDACTED_SECRET]" in redacted

    def test_mock_push_and_status(self, tmp_path):
        def mock_runner(cmd, env):
            if "status" in cmd:
                return 0, 'Kernel "mahletsolomon67/notebook2f6d781851" is "complete"', ""
            if "push" in cmd:
                return 0, 'Kernel "notebook2f6d781851" version 1 successfully pushed.', ""
            return 0, "OK", ""

        cfg = load_music_config()
        client = KaggleMusicClient(config=cfg, runner=mock_runner)
        status_res = client.get_status("mahletsolomon67/notebook2f6d781851")
        assert status_res["status"] == "complete"

        fake_nb_dir = tmp_path / "nb_dir"
        fake_nb_dir.mkdir()
        push_res = client.push_notebook(notebook_dir=fake_nb_dir)
        assert push_res["status"] == "success"


class TestImportAndSelect:
    """Tests for importing results archive and selecting a soundtrack."""

    def test_import_and_select_workflow(self, tmp_path):
        # 1. Create a dummy zip archive simulating Kaggle output
        zip_path = tmp_path / "music_results.zip"
        cand1_wav = tmp_path / "candidate_01.wav"
        cand2_wav = tmp_path / "candidate_02.wav"
        cand3_wav = tmp_path / "candidate_03.wav"
        make_dummy_wav(cand1_wav, duration_s=81.0)
        make_dummy_wav(cand2_wav, duration_s=81.0)
        make_dummy_wav(cand3_wav, duration_s=81.0)

        meta1 = {"candidate_id": "candidate_01", "seed": 71001, "prompt": "Prompt 1"}
        meta1_path = tmp_path / "candidate_01.json"
        meta1_path.write_text(json.dumps(meta1), encoding="utf-8")

        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.write(cand1_wav, "candidate_01.wav")
            zf.write(cand2_wav, "candidate_02.wav")
            zf.write(cand3_wav, "candidate_03.wav")
            zf.write(meta1_path, "candidate_01.json")

        # 2. Setup mock config with temp paths
        cfg = MusicWorkflowConfig(
            candidates_dir=tmp_path / "candidates",
            selected_dir=tmp_path / "selected",
            runs_dir=tmp_path / "runs",
            downloads_dir=tmp_path / "downloads",
        )

        # 3. Import
        import_res = import_music_results(
            archive_path=str(zip_path),
            output_dir=str(cfg.candidates_dir),
            config=cfg,
        )
        assert import_res["status"] == "success"
        assert len(import_res["imported"]) == 3

        # 4. List candidates
        cands = list_candidates(config=cfg)
        assert len(cands) == 3

        # 5. Select candidate_02
        sel_res = select_music_candidate(
            candidate_id="candidate_02",
            reason="Warm balanced strings best matching Grandmother memory tone",
            approved_by="director",
            config=cfg,
        )
        assert sel_res["selected_candidate"] == "candidate_02"
        assert (cfg.selected_dir / "soundtrack.wav").exists()
        assert (cfg.selected_dir / "selected_info.json").exists()

        # Verify selected_info.json content
        with open(cfg.selected_dir / "selected_info.json", "r", encoding="utf-8") as f:
            sel_info = json.load(f)
        assert sel_info["selected_candidate"] == "candidate_02"
        assert "Grandmother memory tone" in sel_info["reason"]
