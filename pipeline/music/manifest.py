"""Music job manifest creator and validator.

Module: pipeline/music/manifest.py
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List

from pipeline.music.cache import compute_music_cache_key
from pipeline.music.config import MusicWorkflowConfig
from pipeline.music.prompt_builder import build_candidate_prompts


def generate_music_job_manifest(
    config: MusicWorkflowConfig,
    job_id: str | None = None,
) -> Dict[str, Any]:
    """Build a complete, reproducible manifest for the 3-candidate ACE-Step job."""
    if not job_id:
        timestamp_str = time.strftime("%Y%m%d_%H%M%S")
        job_id = f"music_{timestamp_str}"

    candidates_meta = build_candidate_prompts(config.prompt_file)
    candidates_list: List[Dict[str, Any]] = []

    gen_params = {
        "guidance_scale": config.guidance_scale,
        "num_inference_steps": config.num_inference_steps,
        "instrumental": config.instrumental,
        "vocals": config.vocals,
        "sample_rate": config.sample_rate,
        "audio_format": config.audio_format,
    }

    for c in candidates_meta:
        cache_key = compute_music_cache_key(
            base_prompt=c["base_prompt"],
            candidate_prompt=c["full_prompt"],
            seed=c["seed"],
            model_name=config.model_name,
            model_version=config.model_version,
            duration_s=config.target_duration_seconds,
            params=gen_params,
        )

        candidates_list.append({
            "candidate_id": c["candidate_id"],
            "variation_title": c["variation_title"],
            "variation_desc": c["variation_desc"],
            "prompt": c["full_prompt"],
            "seed": c["seed"],
            "target_duration_seconds": config.target_duration_seconds,
            "cache_key": cache_key,
            "params": gen_params,
        })

    manifest = {
        "job_id": job_id,
        "project": "the-two-medicines",
        "provider": "kaggle",
        "notebook": config.notebook,
        "model": {
            "name": config.model_name,
            "version": config.model_version,
            "checkpoint": config.model_checkpoint,
        },
        "candidate_count": len(candidates_list),
        "target_duration_seconds": config.target_duration_seconds,
        "duration_tolerance_seconds": config.duration_tolerance_seconds,
        "candidates": candidates_list,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    return manifest


def save_manifest(manifest: Dict[str, Any], output_path: Path) -> Path:
    """Save manifest to JSON file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    return output_path


# Aliases for convenience
create_music_manifest = generate_music_job_manifest
save_music_manifest = lambda manifest, config: save_manifest(manifest, config.manifest_path)

