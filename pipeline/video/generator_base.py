"""Model-Agnostic Video Generator Abstract Base Class and Parameter Models.

Module: pipeline/video/generator_base.py

Provides common interfaces and data contracts for image-to-video backends
(e.g., Stable Video Diffusion XT, Wan 2.2, AnimateDiff, CogVideoX).
Allows adding new generative backends without modifying local packaging,
caching, validation, logging, or assembly code.
"""

from __future__ import annotations

import abc
import hashlib
import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("pipeline.video.generator_base")


@dataclass
class VideoGenerationParams:
    """Standardized generation parameters for model-agnostic video inference."""
    fps: int = 16
    num_frames: int = 25
    width: int = 1024
    height: int = 576
    num_inference_steps: int = 25
    motion_bucket_id: Optional[int] = 127  # Common in SVD (1-255)
    noise_aug_strength: float = 0.02       # Common in SVD
    guidance_scale: Optional[float] = None
    seed: Optional[int] = None
    extra_params: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return {k: v for k, v in d.items() if v is not None}


@dataclass
class ShotVideoInput:
    """Input payload for a single shot to be generated."""
    shot_id: str
    scene_id: str
    keyframe_path: Path
    keyframe_sha256: str
    motion_prompt: str
    target_duration_s: float
    params: VideoGenerationParams = field(default_factory=VideoGenerationParams)


@dataclass
class ModelCapabilities:
    """Metadata detailing the capabilities, supported inputs, and limits of a model."""
    model_id: str
    model_version: str
    backend_name: str
    supported_resolutions: List[Tuple[int, int]]
    supported_fps_range: Tuple[int, int]
    supported_frames_range: Tuple[int, int]
    supports_text_motion_prompt: bool
    supports_image_conditioning: bool
    supports_camera_control: bool
    memory_optimizations: List[str]
    required_dependencies: List[str]
    known_limitations: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class VideoGenerationResult:
    """Result payload from a video generation execution."""
    shot_id: str
    scene_id: str
    success: bool
    model_id: str
    output_video_path: Optional[Path] = None
    elapsed_seconds: float = 0.0
    error_message: Optional[str] = None
    telemetry: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


class VideoGenerator(abc.ABC):
    """Abstract base class for all video generation models and adapters."""

    def __init__(self, model_id: str, device: str = "cuda"):
        self.model_id = model_id
        self.device = device
        self._is_loaded = False

    @abc.abstractmethod
    def get_capabilities(self) -> ModelCapabilities:
        """Return the documented capabilities and constraints of this model adapter."""
        pass

    @abc.abstractmethod
    def validate_environment(self) -> Tuple[bool, List[str]]:
        """Validate GPU, CUDA, RAM, and Python dependencies."""
        pass

    @abc.abstractmethod
    def load_model(self, offload_to_cpu: bool = True) -> bool:
        """Load model weights into memory with optimizations (e.g. CPU offloading, chunking)."""
        pass

    @abc.abstractmethod
    def translate_motion_intent(
        self,
        motion_prompt: str,
        params: VideoGenerationParams
    ) -> Dict[str, Any]:
        """Translate natural language motion intent into model-supported numerical controls.
        
        Must document unsupported instructions rather than silently discarding them.
        """
        pass

    @abc.abstractmethod
    def generate(
        self,
        shot_input: ShotVideoInput,
        output_path: Path
    ) -> VideoGenerationResult:
        """Run image-to-video inference on a single shot input."""
        pass

    @abc.abstractmethod
    def validate_output(self, output_path: Path) -> Tuple[bool, Dict[str, Any]]:
        """Validate generated MP4 container and stream metrics."""
        pass

    @abc.abstractmethod
    def collect_metrics(self) -> Dict[str, Any]:
        """Return hardware, telemetry, and execution metrics from the most recent run."""
        pass


def compute_deterministic_video_cache_key(
    keyframe_sha256: str,
    motion_prompt: str,
    model_id: str,
    model_version: str,
    params: Dict[str, Any],
    seed: Optional[int] = None,
    backend_version: str = "v1"
) -> str:
    """Compute deterministic SHA-256 cache key including all generative parameters."""
    canonical = {
        "backend_version": backend_version,
        "keyframe_sha256": keyframe_sha256.strip(),
        "model_id": model_id.strip(),
        "model_version": model_version.strip(),
        "motion_prompt": motion_prompt.strip(),
        "params": {k: params[k] for k in sorted(params.keys()) if params[k] is not None},
        "seed": seed,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
