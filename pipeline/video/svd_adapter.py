"""Stable Video Diffusion XT (SVD-XT) Model Adapter.

Module: pipeline/video/svd_adapter.py

Implements VideoGenerator interface for stabilityai/stable-video-diffusion-img2vid-xt.
Features:
- Image-conditioned video generation (1024x576, 25 frames @ 6-25 FPS).
- Model CPU offloading (enable_model_cpu_offload) to run within 14.56 GB T4 VRAM.
- Chunked/sliced VAE decoding (enable_vae_slicing) for lower memory spikes.
- Motion translation: maps camera speed/motion cues into motion_bucket_id (1-255).
- Clear documentation of unsupported text-conditioning instructions.
"""

from __future__ import annotations

import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pipeline.video.generator_base import (
    ModelCapabilities,
    ShotVideoInput,
    VideoGenerationParams,
    VideoGenerationResult,
    VideoGenerator,
)

logger = logging.getLogger("pipeline.video.svd_adapter")

SVD_XT_MODEL_ID = "stabilityai/stable-video-diffusion-img2vid-xt"


class SVDXTAdapter(VideoGenerator):
    """Adapter for Stable Video Diffusion XT running via HuggingFace diffusers."""

    def __init__(self, model_id: str = SVD_XT_MODEL_ID, device: str = "cuda"):
        super().__init__(model_id=model_id, device=device)
        self.pipe = None
        self._last_metrics: Dict[str, Any] = {}

    def get_capabilities(self) -> ModelCapabilities:
        return ModelCapabilities(
            model_id=self.model_id,
            model_version="diffusers-svd-xt",
            backend_name="StableVideoDiffusionPipeline",
            supported_resolutions=[(1024, 576)],
            supported_fps_range=(6, 25),
            supported_frames_range=(14, 25),
            supports_text_motion_prompt=False,  # SVD-XT is pure image-conditioned
            supports_image_conditioning=True,
            supports_camera_control=False,     # Indirect via motion_bucket_id
            memory_optimizations=[
                "enable_model_cpu_offload",
                "decode_chunk_size",
                "fp16 precision",
            ],
            required_dependencies=[
                "torch>=2.0.0",
                "diffusers>=0.25.0",
                "transformers>=4.35.0",
                "accelerate>=0.25.0",
                "imageio[ffmpeg]",
            ],
            known_limitations=[
                "Does NOT support natural language text prompts (text instructions are not read by SVD-XT).",
                "Strict native resolution: 1024x576 (aspect ratio 16:9).",
                "Fixed output frame count: 25 frames (approximately 1.0 - 4.1 seconds depending on FPS).",
                "Motion intensity is controlled via single integer motion_bucket_id (1-255), not directional vectors.",
            ],
        )

    def validate_environment(self) -> Tuple[bool, List[str]]:
        """Validate whether the environment can run SVD-XT."""
        issues = []
        try:
            import torch
            if not torch.cuda.is_available() and self.device == "cuda":
                issues.append("CUDA is not available. SVD-XT requires a GPU accelerator.")
            elif torch.cuda.is_available():
                props = torch.cuda.get_device_properties(0)
                vram_gb = props.total_memory / (1024**3)
                if vram_gb < 11.0:
                    issues.append(f"VRAM is {vram_gb:.2f} GB; SVD-XT requires at least 12 GB (T4 ~14.5 GB supported with offloading).")
        except ImportError:
            issues.append("PyTorch is not installed.")

        for pkg in ["diffusers", "transformers", "accelerate", "imageio"]:
            try:
                __import__(pkg)
            except ImportError:
                issues.append(f"Missing required dependency: {pkg}")

        return len(issues) == 0, issues

    def translate_motion_intent(
        self,
        motion_prompt: str,
        params: VideoGenerationParams,
    ) -> Dict[str, Any]:
        """Translate descriptive motion intent into SVD-XT supported parameters.
        
        Maps camera and subject movement adjectives to motion_bucket_id (1-255).
        Documents unsupported text directions.
        """
        prompt_lower = motion_prompt.lower()

        # Motion bucket mapping:
        # Default baseline: 127 (medium motion)
        # Subtle/static: 40-80
        # Dynamic/brisk/hand movement: 140-200
        motion_bucket = params.motion_bucket_id or 127
        unsupported = []

        if any(w in prompt_lower for w in ["static", "subtle", "slow", "slowly", "gentle", "calm", "dolly forward"]):
            motion_bucket = 60
        elif any(w in prompt_lower for w in ["brisk", "walking", "fast", "urgent", "rushing"]):
            motion_bucket = 150
        elif any(w in prompt_lower for w in ["shake", "switching", "handshake", "reaches"]):
            motion_bucket = 175

        # Check for directional/text requests that SVD cannot natively execute
        if "switch" in prompt_lower or "exchange" in prompt_lower or "swapping" in prompt_lower or "swap" in prompt_lower:
            unsupported.append("Exact object hand-switching interaction (requires temporal semantic control).")
        if "camera pans" in prompt_lower or "pan right" in prompt_lower or "tilt" in prompt_lower:
            unsupported.append("Explicit directional camera pan/tilt angle (SVD-XT does not take camera vectors).")
        if "crying" in prompt_lower or "tears" in prompt_lower:
            unsupported.append("Detailed facial grief expression transitions.")

        return {
            "applied_motion_bucket_id": motion_bucket,
            "applied_fps": params.fps,
            "applied_noise_aug_strength": params.noise_aug_strength,
            "unsupported_motion_instructions": unsupported,
            "raw_motion_prompt_preserved": motion_prompt,
        }

    def load_model(self, offload_to_cpu: bool = True) -> bool:
        """Load SVD-XT pipeline with memory optimizations."""
        t_start = time.time()
        try:
            import torch
            from diffusers import StableVideoDiffusionPipeline

            logger.info("Loading SVD-XT pipeline from %s in fp16...", self.model_id)
            self.pipe = StableVideoDiffusionPipeline.from_pretrained(
                self.model_id,
                torch_dtype=torch.float16,
                variant="fp16",
            )

            if offload_to_cpu:
                logger.info("Enabling model CPU offload for T4 memory safety...")
                self.pipe.enable_model_cpu_offload()
            else:
                self.pipe.to(self.device)

            # AutoencoderKLTemporalDecoder uses decode_chunk_size during pipe call instead of enable_vae_slicing
            self._is_loaded = True
            load_time = time.time() - t_start
            self._last_metrics["model_load_time_s"] = round(load_time, 2)
            logger.info("SVD-XT successfully loaded in %.2f seconds.", load_time)
            return True
        except Exception as e:
            logger.error("Failed to load SVD-XT: %s", e)
            self._last_metrics["model_load_error"] = str(e)
            return False

    def generate(
        self,
        shot_input: ShotVideoInput,
        output_path: Path,
    ) -> VideoGenerationResult:
        """Generate video clip using SVD-XT."""
        if not self._is_loaded or self.pipe is None:
            return VideoGenerationResult(
                shot_id=shot_input.shot_id,
                scene_id=shot_input.scene_id,
                success=False,
                model_id=self.model_id,
                error_message="Model is not loaded. Call load_model() first.",
            )

        t_start = time.time()
        try:
            import torch
            from diffusers.utils import export_to_video
            from PIL import Image

            # Load and prepare keyframe image
            if not shot_input.keyframe_path.exists():
                raise FileNotFoundError(f"Keyframe not found: {shot_input.keyframe_path}")

            image = Image.open(shot_input.keyframe_path).convert("RGB")
            # Ensure native 1024x576 resolution
            image = image.resize((1024, 576), Image.Resampling.LANCZOS)

            # Translate motion
            motion_trans = self.translate_motion_intent(shot_input.motion_prompt, shot_input.params)
            motion_bucket = motion_trans["applied_motion_bucket_id"]
            fps = motion_trans["applied_fps"]

            # Set generator seed if provided
            generator = None
            if shot_input.params.seed is not None:
                generator = torch.manual_seed(shot_input.params.seed)

            # Memory tracking before generation
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.reset_peak_memory_stats()

            logger.info("Running SVD-XT inference for shot %s (motion_bucket=%d, fps=%d)...",
                        shot_input.shot_id, motion_bucket, fps)

            frames = self.pipe(
                image,
                decode_chunk_size=8,
                generator=generator,
                motion_bucket_id=motion_bucket,
                noise_aug_strength=shot_input.params.noise_aug_strength,
                num_frames=25,
            ).frames[0]

            output_path.parent.mkdir(parents=True, exist_ok=True)
            export_to_video(frames, str(output_path), fps=fps)

            elapsed_s = time.time() - t_start
            peak_vram_mb = 0.0
            if torch.cuda.is_available():
                peak_vram_mb = torch.cuda.max_memory_allocated() / (1024**2)

            telemetry = {
                "elapsed_seconds": round(elapsed_s, 2),
                "peak_vram_mb": round(peak_vram_mb, 2),
                "motion_translation": motion_trans,
            }

            return VideoGenerationResult(
                shot_id=shot_input.shot_id,
                scene_id=shot_input.scene_id,
                success=True,
                model_id=self.model_id,
                output_video_path=output_path,
                elapsed_seconds=elapsed_s,
                telemetry=telemetry,
                metadata={
                    "resolution": "1024x576",
                    "num_frames": len(frames),
                    "fps": fps,
                    "seed": shot_input.params.seed,
                },
            )

        except Exception as e:
            elapsed_s = time.time() - t_start
            logger.error("Generation failed for shot %s: %s", shot_input.shot_id, e)
            return VideoGenerationResult(
                shot_id=shot_input.shot_id,
                scene_id=shot_input.scene_id,
                success=False,
                model_id=self.model_id,
                elapsed_seconds=elapsed_s,
                error_message=str(e),
            )

    def validate_output(self, output_path: Path) -> Tuple[bool, Dict[str, Any]]:
        """Validate output MP4 container."""
        if not output_path.exists() or output_path.stat().st_size == 0:
            return False, {"error": "File does not exist or is empty"}
        return True, {"file_size_bytes": output_path.stat().st_size}

    def collect_metrics(self) -> Dict[str, Any]:
        return self._last_metrics.copy()
