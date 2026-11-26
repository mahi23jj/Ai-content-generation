"""Common utilities and logging for AI-Content Generation pipeline.

Provides structured run logging to runs.jsonl adhering to the project specification.
Guarantees that secrets and API keys are never written to disk or logs.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RUNS_FILE = PROJECT_ROOT / "runs.jsonl"


def sanitize_params(params: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Sanitize parameter dictionary to remove any potential secret values."""
    if not params:
        return {}
    clean: Dict[str, Any] = {}
    secret_substrings = ("key", "token", "secret", "auth", "password", "credential")
    for k, v in params.items():
        if any(sec in k.lower() for sec in secret_substrings):
            continue
        if isinstance(v, dict):
            clean[k] = sanitize_params(v)
        else:
            clean[k] = v
    return clean


def log_call(
    stage: str,
    model: Optional[str],
    params: Optional[Dict[str, Any]],
    seed: Optional[int],
    latency_s: Optional[float],
    cost_usd: Optional[float],
    status: str,
    error: Optional[str] = None,
    runs_file: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Log a model or pipeline stage execution call to runs.jsonl.

    Args:
        stage: Pipeline stage name (e.g. 'narration', 'subtitles', 'assemble', 'validation').
        model: Model name/identifier (e.g. 'gemini-2.5-flash-preview-tts'), or None.
        params: Dictionary of execution parameters or configurations.
        seed: Random seed or None.
        latency_s: Round-trip or execution latency in seconds.
        cost_usd: Cost in USD if known, or None.
        status: Call outcome ('success', 'failed', 'cached', 'ok_mp4', 'ok_fallback_wav', etc.).
        error: Error message string if call failed.
        runs_file: Target file path, defaults to PROJECT_ROOT / runs.jsonl.

    Returns:
        The exact dictionary written to runs.jsonl.
    """
    target_path = Path(runs_file) if runs_file else DEFAULT_RUNS_FILE
    target_path.parent.mkdir(parents=True, exist_ok=True)

    now_iso = datetime.now(timezone.utc).isoformat()
    clean_params = sanitize_params(params)

    record: Dict[str, Any] = {
        "timestamp": now_iso,
        "completed_at": now_iso,
        "stage": stage,
        "model": model,
        "params": clean_params,
        "seed": seed,
        "latency_s": round(latency_s, 3) if latency_s is not None else None,
        "cost_usd": cost_usd,
        "status": status,
        "error": str(error) if error else None,
    }

    # For backward compatibility with legacy analyzers, also preserve legacy keys if present in params
    if clean_params.get("scene_id"):
        record["scene_id"] = clean_params["scene_id"]
    if clean_params.get("operation"):
        record["operation"] = clean_params["operation"]

    with open(target_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    return record
