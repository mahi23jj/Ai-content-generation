"""Unit tests for storyboard validation and schema compliance."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from jsonschema.validators import Draft202012Validator

from pipeline.validate_storyboard import validate_storyboard


@pytest.fixture
def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


@pytest.fixture
def raw_storyboard(project_root: Path) -> dict:
    storyboard_path = project_root / "storyboard.json"
    with open(storyboard_path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def raw_schema(project_root: Path) -> dict:
    schema_path = project_root / "schema" / "storyboard.schema.json"
    with open(schema_path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_storyboard_passes_validation(project_root: Path):
    """Verify that the official storyboard.json conforms perfectly to the schema."""
    is_valid, errors = validate_storyboard(
        storyboard_path=project_root / "storyboard.json",
        schema_path=project_root / "schema" / "storyboard.schema.json",
    )
    assert is_valid is True, f"Validation failed with errors: {errors}"
    assert len(errors) == 0


def test_storyboard_target_duration_within_expected_window(raw_storyboard: dict):
    """Verify total duration is in the 60-90 second target window for Phase 1."""
    shots = raw_storyboard["shots"]
    end_card = raw_storyboard.get("end_card", {})
    total_duration = sum(s["duration_s"] for s in shots) + end_card.get("duration_s", 0)
    target_duration = raw_storyboard["project"]["target_duration_s"]

    assert 60 <= total_duration <= 90, f"Total duration {total_duration}s not in [60, 90]"
    assert 60 <= target_duration <= 90, f"Target duration {target_duration}s not in [60, 90]"
    assert total_duration == target_duration


def test_storyboard_shot_count_between_8_and_12(raw_storyboard: dict):
    """Verify shot count is between 8 and 12."""
    shots = raw_storyboard["shots"]
    assert 8 <= len(shots) <= 12, f"Expected between 8 and 12 shots, got {len(shots)}"


def test_storyboard_cues_format(raw_storyboard: dict):
    """Verify all shots have valid subtitles_en cues matching line and length constraints."""
    import re
    cue_pattern = re.compile(r"^[^\n]{1,42}(\n[^\n]{1,42})?$")
    for s in raw_storyboard["shots"]:
        cues = s.get("subtitles_en", [])
        assert len(cues) >= 1
        for cue in cues:
            assert cue_pattern.match(cue), f"Cue violates format: {repr(cue)}"


def test_missing_required_fields_fails_schema(raw_storyboard: dict, raw_schema: dict):
    """Verify removing required fields raises validation errors."""
    validator = Draft202012Validator(raw_schema)

    # Missing project description
    bad_data = copy.deepcopy(raw_storyboard)
    del bad_data["project"]["description"]
    errors = list(validator.iter_errors(bad_data))
    assert len(errors) > 0
    assert any("description" in e.message for e in errors)

    # Missing characters section
    bad_data = copy.deepcopy(raw_storyboard)
    del bad_data["characters"]
    errors = list(validator.iter_errors(bad_data))
    assert len(errors) > 0

    # Missing end_card section
    bad_data = copy.deepcopy(raw_storyboard)
    del bad_data["end_card"]
    errors = list(validator.iter_errors(bad_data))
    assert len(errors) > 0


def test_invalid_output_format_fails_schema(raw_storyboard: dict, raw_schema: dict):
    """Verify an unsupported output format is rejected."""
    validator = Draft202012Validator(raw_schema)
    bad_data = copy.deepcopy(raw_storyboard)
    bad_data["project"]["output_formats"] = ["3:2"]
    errors = list(validator.iter_errors(bad_data))
    assert len(errors) > 0


def test_invalid_shot_id_fails_schema(raw_storyboard: dict, raw_schema: dict):
    """Verify shot id format constraint (^scene_[0-9]{2,}$) is enforced."""
    validator = Draft202012Validator(raw_schema)
    bad_data = copy.deepcopy(raw_storyboard)
    bad_data["shots"][0]["id"] = "shot_custom"
    errors = list(validator.iter_errors(bad_data))
    assert len(errors) > 0


def test_empty_shots_array_fails_schema(raw_storyboard: dict, raw_schema: dict):
    """Verify empty shots array is rejected (minItems: 1)."""
    validator = Draft202012Validator(raw_schema)
    bad_data = copy.deepcopy(raw_storyboard)
    bad_data["shots"] = []
    errors = list(validator.iter_errors(bad_data))
    assert len(errors) > 0
