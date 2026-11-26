"""Configuration loader for Kaggle video generation workflow.

Module: pipeline/video/config.py

Reads settings from config/kaggle.yaml and environment variables (.env).
Guarantees that secrets and API tokens are never logged or exposed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "kaggle.yaml"
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"


def load_env_file(env_path: Path = DEFAULT_ENV_PATH) -> None:
    """Load key-value pairs from .env into os.environ without overwriting existing vars."""
    if not env_path.exists():
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if k and k not in os.environ and v:
                    os.environ[k] = v
    except Exception:
        pass


@dataclass
class KaggleWorkflowConfig:
    """Configuration settings for Kaggle API dataset and kernel management."""

    username: str = "mahletsolomon67"
    dataset_slug: str = "the-two-medicines-keyframes"
    dataset_title: str = "The Two Medicines Keyframes"
    kernel_slug: str = "notebook2f6d781851"
    kernel_title: str = "The Two Medicines - Wan 2.2 Video Generation"
    accelerator: str = "nvidia-tesla-t4-2"
    enable_gpu: bool = True
    enable_internet: bool = True
    timeout_seconds: int = 7200

    # Paths (relative to PROJECT_ROOT)
    bundle_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "kaggle_bundle")
    bundle_zip: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "kaggle_keyframes_bundle.zip")
    download_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "outputs" / "kaggle_video_outputs")
    local_video_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "assets" / "video")
    notebook_path: Path = field(default_factory=lambda: PROJECT_ROOT / "notebooks" / "wan_video_generation.ipynb")
    kernel_metadata_path: Path = field(default_factory=lambda: PROJECT_ROOT / "notebooks" / "kernel-metadata.json")

    @property
    def dataset_id(self) -> str:
        return f"{self.username}/{self.dataset_slug}"

    @property
    def kernel_id(self) -> str:
        return f"{self.username}/{self.kernel_slug}"

    def get_credentials(self) -> Dict[str, Optional[str]]:
        """Return credentials safely without printing."""
        return {
            "username": os.environ.get("KAGGLE_USERNAME"),
            "key": os.environ.get("KAGGLE_KEY"),
            "token": os.environ.get("KAGGLE_API_TOKEN"),
        }

    def has_credentials(self) -> bool:
        """Check if any valid Kaggle credential source exists."""
        creds = self.get_credentials()
        has_env_key = bool(creds["username"] and creds["key"])
        has_token = bool(creds["token"])
        has_json_file = (Path.home() / ".kaggle" / "kaggle.json").exists()
        return has_env_key or has_token or has_json_file

    def auth_type(self) -> str:
        """Return the credential method detected."""
        creds = self.get_credentials()
        if creds.get("token"):
            return "KAGGLE_API_TOKEN"
        if creds.get("username") and creds.get("key"):
            return "KAGGLE_USERNAME + KAGGLE_KEY"
        if (Path.home() / ".kaggle" / "kaggle.json").exists():
            return "kaggle.json"
        return "NONE"


def load_kaggle_config(config_path: Path = DEFAULT_CONFIG_PATH) -> KaggleWorkflowConfig:
    """Load configuration from config/kaggle.yaml with environment fallback."""
    load_env_file()

    data: Dict[str, Any] = {}
    if config_path.exists():
        try:
            import yaml
            with open(config_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except Exception:
            pass

    k_cfg = data.get("kaggle", {})
    p_cfg = data.get("paths", {})

    username = (
        k_cfg.get("username")
        or os.environ.get("KAGGLE_USERNAME")
        or "mahletsolomon67"
    )

    def resolve_p(val: Optional[str], default_path: Path) -> Path:
        if not val:
            return default_path
        p = Path(val)
        return p if p.is_absolute() else PROJECT_ROOT / p

    return KaggleWorkflowConfig(
        username=username,
        dataset_slug=k_cfg.get("dataset_slug", "the-two-medicines-keyframes"),
        dataset_title=k_cfg.get("dataset_title", "The Two Medicines Keyframes"),
        kernel_slug=k_cfg.get("kernel_slug", "the-two-medicines-wan22"),
        kernel_title=k_cfg.get("kernel_title", "The Two Medicines - Wan 2.2 Video Generation"),
        accelerator=k_cfg.get("accelerator", "nvidia-tesla-t4-2"),
        enable_gpu=k_cfg.get("enable_gpu", True),
        enable_internet=k_cfg.get("enable_internet", True),
        timeout_seconds=k_cfg.get("timeout_seconds", 7200),
        bundle_dir=resolve_p(p_cfg.get("bundle_dir"), PROJECT_ROOT / "outputs" / "kaggle_bundle"),
        bundle_zip=resolve_p(p_cfg.get("bundle_zip"), PROJECT_ROOT / "outputs" / "kaggle_keyframes_bundle.zip"),
        download_dir=resolve_p(p_cfg.get("download_dir"), PROJECT_ROOT / "outputs" / "kaggle_video_outputs"),
        local_video_dir=resolve_p(p_cfg.get("local_video_dir"), PROJECT_ROOT / "assets" / "video"),
        notebook_path=resolve_p(p_cfg.get("notebook_path"), PROJECT_ROOT / "notebooks" / "wan_video_generation.ipynb"),
        kernel_metadata_path=resolve_p(p_cfg.get("kernel_metadata_path"), PROJECT_ROOT / "notebooks" / "kernel-metadata.json"),
    )
