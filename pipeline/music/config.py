"""Configuration model and loader for ACE-Step Music Generation pipeline.

Module: pipeline/music/config.py
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "music.yaml"
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"


def load_env_file(env_path: Path = DEFAULT_ENV_PATH) -> None:
    """Load key-value pairs from .env into os.environ if present."""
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
class ValidationConfig:
    min_duration_s: float = 71.0
    max_duration_s: float = 91.0


@dataclass
class KaggleConfigWrapper:
    kernel_id: str = "mahletsolomon67/notebook2f6d781851"
    accelerator: str = "nvidia-tesla-t4-2"
    internet_enabled: bool = True


@dataclass
class MusicWorkflowConfig:
    """Configuration settings for ACE-Step music generation workflow."""

    # Kaggle
    username: str = "mahletsolomon67"
    notebook: str = "mahletsolomon67/notebook2f6d781851"
    kernel_slug: str = "notebook2f6d781851"
    accelerator: str = "nvidia-tesla-t4-2"
    enable_gpu: bool = True
    enable_internet: bool = True
    timeout_seconds: int = 3600

    # Model
    model_name: str = "ACE-Step-1.5"
    model_version: str = "1.5"
    model_checkpoint: str = "ACE-Step/ACE-Step-1.5"

    # Generation
    candidate_count: int = 3
    instrumental: bool = True
    vocals: bool = False
    target_duration_seconds: float = 81.0
    duration_tolerance_seconds: float = 10.0
    sample_rate: int = 44100
    audio_format: str = "wav"
    guidance_scale: float = 7.0
    num_inference_steps: int = 50

    # Paths
    prompt_file: Path = field(default_factory=lambda: PROJECT_ROOT / "config" / "soundtrack_prompt.txt")
    candidates_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "assets" / "music" / "candidates")
    selected_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "assets" / "music" / "selected")
    runs_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "runs" / "music")
    downloads_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "runs" / "music" / "downloads")
    kaggle_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "pipeline" / "music" / "kaggle")

    @property
    def project_name(self) -> str:
        return "The Two Medicines (ሁለቱ መድኃኒቶች)"

    @property
    def model_id(self) -> str:
        return self.model_name

    @property
    def target_duration_s(self) -> float:
        return self.target_duration_seconds

    @property
    def music_dir(self) -> Path:
        return PROJECT_ROOT / "assets" / "music"

    @property
    def manifest_path(self) -> Path:
        return self.music_dir / "job_manifest.json"

    @property
    def validation(self) -> ValidationConfig:
        return ValidationConfig(
            min_duration_s=self.target_duration_seconds - self.duration_tolerance_seconds,
            max_duration_s=self.target_duration_seconds + self.duration_tolerance_seconds,
        )

    @property
    def kaggle(self) -> KaggleConfigWrapper:
        return KaggleConfigWrapper(
            kernel_id=self.notebook,
            accelerator=self.accelerator,
            internet_enabled=self.enable_internet,
        )

    @property
    def candidates(self) -> list:
        return ["candidate_01", "candidate_02", "candidate_03"]

    def has_credentials(self) -> bool:
        """Verify presence of Kaggle credentials in env or ~/.kaggle/kaggle.json."""
        token = os.environ.get("KAGGLE_API_TOKEN")
        user = os.environ.get("KAGGLE_USERNAME")
        key = os.environ.get("KAGGLE_KEY")
        json_file = (Path.home() / ".kaggle" / "kaggle.json").exists()
        return bool(token or (user and key) or json_file)

    def auth_type(self) -> str:
        if os.environ.get("KAGGLE_API_TOKEN"):
            return "KAGGLE_API_TOKEN"
        if os.environ.get("KAGGLE_USERNAME") and os.environ.get("KAGGLE_KEY"):
            return "KAGGLE_USERNAME + KAGGLE_KEY"
        if (Path.home() / ".kaggle" / "kaggle.json").exists():
            return "kaggle.json"
        return "NONE"


MusicConfig = MusicWorkflowConfig



def load_music_config(config_path: Path = DEFAULT_CONFIG_PATH) -> MusicWorkflowConfig:
    """Load configuration from config/music.yaml with fallback to defaults."""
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
    m_cfg = data.get("model", {})
    g_cfg = data.get("generation", {})
    p_cfg = data.get("paths", {})

    def resolve_p(val: Optional[str], default: Path) -> Path:
        if not val:
            return default
        p = Path(val)
        return p if p.is_absolute() else PROJECT_ROOT / p

    return MusicWorkflowConfig(
        username=os.environ.get("KAGGLE_USERNAME") or k_cfg.get("username", "mahletsolomon67"),
        notebook=k_cfg.get("notebook", "mahletsolomon67/notebook2f6d781851"),
        kernel_slug=k_cfg.get("kernel_slug", "notebook2f6d781851"),
        accelerator=k_cfg.get("accelerator", "nvidia-tesla-t4-2"),
        enable_gpu=k_cfg.get("enable_gpu", True),
        enable_internet=k_cfg.get("enable_internet", True),
        timeout_seconds=k_cfg.get("timeout_seconds", 3600),
        model_name=m_cfg.get("name", "ACE-Step-1.5"),
        model_version=m_cfg.get("version", "1.5"),
        model_checkpoint=m_cfg.get("checkpoint", "ACE-Step/ACE-Step-1.5"),
        candidate_count=g_cfg.get("candidate_count", 3),
        instrumental=g_cfg.get("instrumental", True),
        vocals=g_cfg.get("vocals", False),
        target_duration_seconds=float(g_cfg.get("target_duration_seconds", 81.0)),
        duration_tolerance_seconds=float(g_cfg.get("duration_tolerance_seconds", 10.0)),
        sample_rate=int(g_cfg.get("sample_rate", 44100)),
        audio_format=g_cfg.get("audio_format", "wav"),
        guidance_scale=float(g_cfg.get("guidance_scale", 7.0)),
        num_inference_steps=int(g_cfg.get("num_inference_steps", 50)),
        prompt_file=resolve_p(p_cfg.get("prompt_file"), PROJECT_ROOT / "config" / "soundtrack_prompt.txt"),
        candidates_dir=resolve_p(p_cfg.get("candidates_dir"), PROJECT_ROOT / "assets" / "music" / "candidates"),
        selected_dir=resolve_p(p_cfg.get("selected_dir"), PROJECT_ROOT / "assets" / "music" / "selected"),
        runs_dir=resolve_p(p_cfg.get("runs_dir"), PROJECT_ROOT / "runs" / "music"),
        downloads_dir=resolve_p(p_cfg.get("downloads_dir"), PROJECT_ROOT / "runs" / "music" / "downloads"),
        kaggle_dir=resolve_p(p_cfg.get("kaggle_dir"), PROJECT_ROOT / "pipeline" / "music" / "kaggle"),
    )
