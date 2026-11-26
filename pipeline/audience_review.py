"""Collect and validate audience review records for The Two Medicines."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = PROJECT_ROOT / "audience_reviews.json"


def validate_review(review: dict[str, Any], expected_index: int) -> list[str]:
    errors: list[str] = []
    required = [
        "participant_id",
        "audience_segment",
        "consent_to_quote",
        "formats_seen",
        "what_worked",
        "what_to_change",
        "storyboard_change",
        "quote",
    ]
    for field in required:
        if field not in review:
            errors.append(f"participant {expected_index}: missing {field}")
    participant_id = str(review.get("participant_id", "")).strip()
    if not participant_id:
        errors.append(f"participant {expected_index}: participant_id is empty")
    if not isinstance(review.get("consent_to_quote"), bool):
        errors.append(f"participant {expected_index}: consent_to_quote must be true or false")
    for field in ("what_worked", "what_to_change", "storyboard_change"):
        if not str(review.get(field, "")).strip():
            errors.append(f"participant {expected_index}: {field} is empty")
    return errors


def load_reviews(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"test": "Test 3 - Near-Final Radio/Video Cut", "participants": []}
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not isinstance(data.get("participants"), list):
        raise ValueError("Audience review file must contain a 'participants' list")
    return data


def save_reviews(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def validate_review_file(path: Path, required_count: int = 3) -> list[str]:
    data = load_reviews(path)
    participants = data["participants"]
    if len(participants) < required_count:
        return [f"Expected {required_count} completed participants; found {len(participants)}"]

    errors: list[str] = []
    seen_ids: set[str] = set()
    for index, review in enumerate(participants[:required_count], start=1):
        if not isinstance(review, dict):
            errors.append(f"participant {index}: entry must be a JSON object")
            continue
        errors.extend(validate_review(review, index))
        participant_id = str(review.get("participant_id", "")).strip()
        if participant_id in seen_ids:
            errors.append(f"duplicate participant_id: {participant_id}")
        seen_ids.add(participant_id)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or validate Test 3 audience reviews")
    parser.add_argument("--init", action="store_true", help="Create a blank audience review file")
    parser.add_argument("--validate", action="store_true", help="Validate three completed reviews")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="Audience review JSON path")
    args = parser.parse_args()

    output = Path(args.output)
    if args.init:
        if not output.exists():
            save_reviews(output, {"test": "Test 3 - Near-Final Radio/Video Cut", "participants": []})
        print(str(output))
        return 0
    if args.validate:
        errors = validate_review_file(output)
        if errors:
            for error in errors:
                print(f"[ERROR] {error}")
            return 1
        print("[SUCCESS] Three completed audience reviews are valid.")
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
