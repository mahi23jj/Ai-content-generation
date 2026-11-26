"""Backward-compatible bridge for logging_utils to common.py."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from pipeline.common import log_call, sanitize_params


def sanitize_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    return sanitize_params(config)


def log_run(
    runs_file: Path | str,
    stage: str,
    scene_id: str,
    operation: str,
    model: Optional[str] = None,
    input_path: Optional[Path | str] = None,
    output_path: Optional[Path | str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    latency_seconds: Optional[float] = None,
    duration_seconds: Optional[float] = None,
    status: str = "success",
    error: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None,
    cost_usd: Optional[float] = None,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Compatibility wrapper that routes through pipeline.common.log_call."""
    params: Dict[str, Any] = dict(config or {})
    params["scene_id"] = scene_id
    params["operation"] = operation
    if input_path:
        params["input_path"] = str(input_path)
    if output_path:
        params["output_path"] = str(output_path)
    if duration_seconds is not None:
        params["duration_seconds"] = duration_seconds

    if latency_seconds is None and start_time and end_time:
        latency_seconds = (end_time - start_time).total_seconds()

    return log_call(
        stage=stage,
        model=model,
        params=params,
        seed=seed,
        latency_s=latency_seconds,
        cost_usd=cost_usd,
        status=status,
        error=error,
        runs_file=runs_file,
    )
