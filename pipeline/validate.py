"""Storyboard validation module for 'The Two Medicines' AI Film Project.

Validates storyboard.json against schema/storyboard.schema.json using JSON Schema Draft 2020-12
and logs validation results through pipeline.common.log_call.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, List, Optional, Tuple

import jsonschema
from jsonschema.validators import Draft202012Validator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.common import log_call

CUE_PATTERN = re.compile(r"^[^\n]{1,42}(\n[^\n]{1,42})?$")


def load_json(file_path: Path) -> Any:
    """Load and parse a JSON file."""
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def validate_storyboard(
    storyboard_path: Path | str | None = None,
    schema_path: Path | str | None = None,
    log_to_runs: bool = True,
) -> Tuple[bool, List[str]]:
    """Validate storyboard.json against schema/storyboard.schema.json.

    Args:
        storyboard_path: Optional path to storyboard.json.
        schema_path: Optional path to storyboard.schema.json.
        log_to_runs: Whether to append a record to runs.jsonl via log_call.

    Returns:
        (is_valid, list_of_error_strings)
    """
    start_t = time.time()
    res_storyboard = (
        Path(storyboard_path) if storyboard_path else PROJECT_ROOT / "storyboard.json"
    )
    res_schema = (
        Path(schema_path)
        if schema_path
        else PROJECT_ROOT / "schema" / "storyboard.schema.json"
    )

    error_messages: List[str] = []

    try:
        storyboard_data = load_json(res_storyboard)
    except Exception as e:
        error_messages.append(f"Failed to read storyboard JSON: {e}")
        latency = time.time() - start_t
        if log_to_runs:
            log_call(
                stage="validation",
                model=None,
                params={"storyboard": str(res_storyboard), "schema": str(res_schema)},
                seed=None,
                latency_s=latency,
                cost_usd=0.0,
                status="failed",
                error=error_messages[0],
            )
        return False, error_messages

    try:
        schema_data = load_json(res_schema)
    except Exception as e:
        error_messages.append(f"Failed to read schema JSON: {e}")
        latency = time.time() - start_t
        if log_to_runs:
            log_call(
                stage="validation",
                model=None,
                params={"storyboard": str(res_storyboard), "schema": str(res_schema)},
                seed=None,
                latency_s=latency,
                cost_usd=0.0,
                status="failed",
                error=error_messages[0],
            )
        return False, error_messages

    validator = Draft202012Validator(schema_data)
    errors = sorted(validator.iter_errors(storyboard_data), key=lambda e: [str(p) for p in e.path])

    for err in errors:
        path_str = " -> ".join([str(p) for p in err.path]) if err.path else "root"
        error_messages.append(f"Validation error at '{path_str}': {err.message}")

    # Semantic check: shots count and required fields
    shots = storyboard_data.get("shots", [])
    if isinstance(shots, list):
        shot_count = len(shots)
        if shot_count < 8:
            error_messages.append(f"Shot count is {shot_count}; must be between 8 and 12 (under 8).")
        elif shot_count > 12:
            error_messages.append(f"Shot count is {shot_count}; must be between 8 and 12 (over 12).")

        for idx, shot in enumerate(shots):
            if not isinstance(shot, dict):
                continue
            shot_id = shot.get("id", f"index_{idx}")
            if not shot.get("reason"):
                error_messages.append(f"Shot '{shot_id}' is missing required 'reason' field.")
            if "duration_s" not in shot:
                error_messages.append(f"Shot '{shot_id}' is missing required 'duration_s' field.")
            if "seed" not in shot:
                error_messages.append(f"Shot '{shot_id}' is missing required 'seed' field.")
            if not shot.get("image_prompt"):
                error_messages.append(f"Shot '{shot_id}' is missing required 'image_prompt' field.")
            if not shot.get("motion_prompt"):
                error_messages.append(f"Shot '{shot_id}' is missing required 'motion_prompt' field.")
            if not shot.get("narration"):
                error_messages.append(f"Shot '{shot_id}' is missing required 'narration' field.")

            cues = shot.get("subtitles_en")
            if not isinstance(cues, list) or len(cues) == 0:
                error_messages.append(f"Shot '{shot_id}' is missing required non-empty 'subtitles_en' list.")
            else:
                for c_idx, cue in enumerate(cues):
                    if not isinstance(cue, str):
                        error_messages.append(f"Shot '{shot_id}' cue {c_idx} must be a string.")
                    elif not CUE_PATTERN.match(cue):
                        lines = cue.split("\n")
                        error_messages.append(
                            f"Shot '{shot_id}' cue {c_idx} violates constraints (max 2 lines, <=42 chars/line): lines={len(lines)}, lens={[len(l) for l in lines]}."
                        )

    # End card checks
    end_card = storyboard_data.get("end_card", {})
    if isinstance(end_card, dict):
        if "duration_s" not in end_card:
            error_messages.append("End card is missing required 'duration_s' field.")
        if not end_card.get("text_amharic"):
            error_messages.append("End card is missing required 'text_amharic' field.")
        if not end_card.get("text_english"):
            error_messages.append("End card is missing required 'text_english' field.")
        if not end_card.get("ai_disclosure"):
            error_messages.append("End card is missing required 'ai_disclosure' field.")

    is_valid = len(error_messages) == 0
    latency = time.time() - start_t

    if log_to_runs:
        log_call(
            stage="validation",
            model=None,
            params={
                "storyboard": str(res_storyboard),
                "schema": str(res_schema),
                "shot_count": len(shots) if isinstance(shots, list) else 0,
            },
            seed=None,
            latency_s=latency,
            cost_usd=0.0,
            status="success" if is_valid else "failed",
            error=None if is_valid else "; ".join(error_messages[:3]),
        )

    return is_valid, error_messages


def validate_or_exit(
    storyboard_path: Path | str | None = None,
    schema_path: Path | str | None = None,
) -> None:
    """Validate storyboard and exit with status code 1 if invalid."""
    is_valid, errors = validate_storyboard(storyboard_path, schema_path)
    if not is_valid:
        print("[ERROR] Storyboard validation failed:")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate storyboard.json against schema")
    parser.add_argument("--storyboard", default=None, help="Path to storyboard.json")
    parser.add_argument("--schema", default=None, help="Path to storyboard.schema.json")
    args = parser.parse_args()

    is_valid, errors = validate_storyboard(args.storyboard, args.schema)
    if is_valid:
        print("[OK] Storyboard validation succeeded with schema Draft 2020-12.")
        return 0
    else:
        print(f"[FAIL] Storyboard validation failed with {len(errors)} error(s):")
        for err in errors:
            print(f"  - {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
