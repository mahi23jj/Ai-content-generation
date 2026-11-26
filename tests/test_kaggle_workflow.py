"""
Unit tests for the Kaggle video generation workflow.
Ensures zero real Kaggle API/network calls or GPU consumption.
All CLI interactions are mocked.
"""

import os
import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

from pipeline.video.config import KaggleWorkflowConfig, load_kaggle_config
from pipeline.video.kaggle_client import KaggleCLIClient, redact_secrets
from pipeline.video.kaggle_workflow import KaggleWorkflowOrchestrator


class TestKaggleWorkflowConfig:
    def test_load_default_config(self, tmp_path, monkeypatch):
        monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
        dummy_yaml = tmp_path / "kaggle.yaml"
        dummy_yaml.write_text("""
kaggle:
  username: "testuser"
  dataset_slug: "two-medicines-bundle"
  kernel_slug: "wan-video-generation"
  accelerator: "nvidia-tesla-t4-2"
paths:
  download_dir: "outputs/kaggle_video_outputs"
""", encoding="utf-8")
        
        cfg = load_kaggle_config(dummy_yaml)
        assert cfg.username == "testuser"
        assert cfg.dataset_slug == "two-medicines-bundle"
        assert cfg.kernel_slug == "wan-video-generation"
        assert cfg.accelerator == "nvidia-tesla-t4-2"
        assert cfg.dataset_id == "testuser/two-medicines-bundle"
        assert cfg.kernel_id == "testuser/wan-video-generation"

    def test_env_credentials_detection(self, monkeypatch):
        monkeypatch.setenv("KAGGLE_USERNAME", "env_user")
        monkeypatch.setenv("KAGGLE_KEY", "env_key123")
        monkeypatch.delenv("KAGGLE_API_TOKEN", raising=False)
        
        cfg = KaggleWorkflowConfig()
        assert cfg.has_credentials() is True
        assert cfg.auth_type() == "KAGGLE_USERNAME + KAGGLE_KEY"

    def test_api_token_detection(self, monkeypatch):
        monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
        monkeypatch.delenv("KAGGLE_KEY", raising=False)
        monkeypatch.setenv("KAGGLE_API_TOKEN", "token_abc_xyz")
        
        cfg = KaggleWorkflowConfig()
        assert cfg.has_credentials() is True
        assert cfg.auth_type() == "KAGGLE_API_TOKEN"

    def test_missing_credentials(self, monkeypatch, tmp_path):
        monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
        monkeypatch.delenv("KAGGLE_KEY", raising=False)
        monkeypatch.delenv("KAGGLE_API_TOKEN", raising=False)
        
        with patch.object(Path, "home", return_value=tmp_path):
            cfg = KaggleWorkflowConfig()
            assert cfg.has_credentials() is False
            assert cfg.auth_type() == "NONE"


class TestKaggleCLIClient:
    def test_redact_secrets(self, monkeypatch):
        token = "998877665544332211"
        monkeypatch.setenv("KAGGLE_API_TOKEN", token)
        raw = f"Error connecting with token {token} and secret key."
        redacted = redact_secrets(raw)
        assert token not in redacted
        assert "[REDACTED_SECRET]" in redacted

    def test_mock_command_execution(self):
        def fake_runner(cmd, env=None):
            return 0, "Mock Kaggle Output", ""

        client = KaggleCLIClient(runner=fake_runner)
        code, stdout, stderr = client._runner(["datasets", "list"])
        assert code == 0
        assert "Mock Kaggle Output" in stdout

    def test_auth_check_success(self):
        def fake_runner(cmd, env=None):
            if "--version" in cmd:
                return 0, "Kaggle API 1.6.0", ""
            return 0, "Current User: testuser", ""

        client = KaggleCLIClient(runner=fake_runner)
        is_valid, msg = client.validate_auth()
        assert is_valid is True
        assert "verified successfully" in msg

    def test_auth_check_failure(self):
        def fake_runner(cmd, env=None):
            if "--version" in cmd:
                return 0, "Kaggle API 1.6.0", ""
            return 1, "", "401 Unauthorized"

        client = KaggleCLIClient(runner=fake_runner)
        is_valid, msg = client.validate_auth()
        assert is_valid is False
        assert "failed" in msg

    def test_kernel_status_detection(self):
        def fake_runner(cmd, env=None):
            return 0, "Kernel status: running", ""

        client = KaggleCLIClient(runner=fake_runner)
        ok, out, meta = client.get_kernel_status("testuser/test-kernel")
        assert ok is True
        assert meta["status"] == "running"


class TestKaggleWorkflowOrchestrator:
    @pytest.fixture
    def mock_orchestrator(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KAGGLE_USERNAME", "testuser")
        monkeypatch.setenv("KAGGLE_KEY", "testkey")
        
        cfg = KaggleWorkflowConfig(
            username="testuser",
            dataset_slug="two-medicines-bundle",
            kernel_slug="wan-video-generation",
            bundle_dir=tmp_path / "bundle",
            bundle_zip=tmp_path / "bundle.zip",
            download_dir=tmp_path / "downloads"
        )
        
        def fake_runner(cmd, env=None):
            cmd_str = " ".join(cmd)
            if "--version" in cmd_str:
                return 0, "Kaggle API 1.6.14", ""
            if "config view" in cmd_str:
                return 0, "Kaggle config ok", ""
            if "datasets list" in cmd_str:
                return 0, "Authenticated list", ""
            if "datasets version" in cmd_str:
                return 0, "Dataset version created", ""
            if "datasets create" in cmd_str:
                return 0, "Dataset created", ""
            if "kernels status" in cmd_str:
                return 0, "Kernel status: complete", ""
            if "kernels push" in cmd_str:
                return 0, "Kernel version pushed", ""
            if "kernels output" in cmd_str:
                return 0, "Output downloaded", ""
            return 0, "OK", ""

        mock_client = KaggleCLIClient(runner=fake_runner)
        orch = KaggleWorkflowOrchestrator(config=cfg, client=mock_client)
        return orch

    def test_validate_action(self, mock_orchestrator):
        # Validate does not touch network when mocked, checks local prerequisites
        assert mock_orchestrator.validate() is True

    def test_prepare_bundle_action(self, mock_orchestrator):
        out_zip = mock_orchestrator.prepare()
        assert out_zip.exists()
        assert (mock_orchestrator.config.bundle_dir / "keyframes_manifest.json").exists()
        assert (mock_orchestrator.config.bundle_dir / "dataset-metadata.json").exists()

    def test_upload_dataset_mocked(self, mock_orchestrator):
        mock_orchestrator.prepare()
        success = mock_orchestrator.upload()
        assert success is True

    def test_push_notebook_mocked(self, mock_orchestrator):
        success = mock_orchestrator.push_notebook()
        assert success is True
        assert mock_orchestrator.config.kernel_metadata_path.exists()

    def test_status_mocked(self, mock_orchestrator):
        ok, status = mock_orchestrator.status()
        assert ok is True
        assert status == "complete"

    def test_download_mocked(self, mock_orchestrator):
        success = mock_orchestrator.download()
        assert success is True
        assert mock_orchestrator.config.download_dir.exists()

    def test_run_guard_action(self, mock_orchestrator):
        success = mock_orchestrator.run(shot_id="shot_01", run_mode="single", force=False)
        assert success is True
