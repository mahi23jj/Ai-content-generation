"""Deterministic Cache Key Calculation for Music Generation.

Module: pipeline/music/cache.py
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Optional


def compute_music_cache_key(
    base_prompt: str,
    candidate_prompt: str,
    seed: Optional[int],
    model_name: str,
    model_version: str,
    duration_s: float,
    params: Dict[str, Any],
    pipeline_version: str = "v1",
) -> str:
    """Compute deterministic SHA-256 cache key for a music candidate."""
    canonical = {
        "pipeline_version": pipeline_version,
        "base_prompt": base_prompt.strip(),
        "candidate_prompt": candidate_prompt.strip(),
        "seed": seed,
        "model_name": model_name.strip(),
        "model_version": model_version.strip(),
        "target_duration_s": round(duration_s, 2),
        "params": {k: params[k] for k in sorted(params.keys()) if params[k] is not None},
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
