"""Unit tests for Character Reference Candidate configuration and runner.

Module: tests/test_references.py
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from pipeline.references import (
    DEFAULT_CANDIDATES_CONFIG,
    ReferenceCandidateRunner,
    load_candidate_configurations,
)
from tests.test_keyframes import create_dummy_png_bytes


def test_candidate_configuration_structure():
    """Verify character_candidates.json contains exactly 4 well-structured candidates."""
    config = load_candidate_configurations()
    assert config["target_character"] == "father"
    assert config["model"] == "@cf/black-forest-labs/flux-2-klein-4b"

    candidates = config["candidates"]
    assert len(candidates) == 4

    candidate_ids = [c["id"] for c in candidates]
    assert candidate_ids == ["candidate_01", "candidate_02", "candidate_03", "candidate_04"]

    seeds = set()
    for c in candidates:
        assert c["prompt"]
        assert c["seed"]
        assert c["seed"] not in seeds
        seeds.add(c["seed"])
        assert "candidates/candidate_" in c["output_path"]
        assert "no text" in c["prompt"].lower()
        assert "father" in c["prompt"].lower()


def test_reference_runner_dry_run_makes_zero_api_calls():
    """Verify reference candidate dry run produces previews without calling Cloudflare."""
    mock_client = MagicMock()
    runner = ReferenceCandidateRunner(client=mock_client)

    preview = runner.preview_candidates()
    assert len(preview) == 4
    assert mock_client.generate_image.call_count == 0

    res = runner.generate_all_candidates(dry_run=True)
    assert res["total"] == 4
    assert len(res["dry_run"]) == 4
    assert len(res["success"]) == 0
    assert mock_client.generate_image.call_count == 0


def test_reference_runner_single_candidate_mock_generation(tmp_path):
    """Verify runner generates image, companion JSON metadata, and respects caching."""
    valid_png = create_dummy_png_bytes(1024, 576)
    mock_client = MagicMock()
    mock_client.generate_image.return_value = (valid_png, {"model": "mock_model"})

    # Create temporary config
    config = load_candidate_configurations()
    # Reroute candidate paths to tmp_path
    for c in config["candidates"]:
        c["output_path"] = str((tmp_path / f"{c['id']}.png").relative_to(Path.cwd(), walk_up=True)) if False else str(tmp_path / f"{c['id']}.png")
        c["meta_path"] = str(tmp_path / f"{c['id']}.json")

    tmp_config_file = tmp_path / "candidates.json"
    tmp_config_file.write_text(json.dumps(config), encoding="utf-8")

    runner = ReferenceCandidateRunner(config_path=tmp_config_file, client=mock_client)

    # 1. First run generates
    res1 = runner.generate_candidate("candidate_01", force=False)
    assert res1["status"] == "success"
    assert mock_client.generate_image.call_count == 1

    out_file = Path(res1["output_path"])
    assert out_file.exists()
    assert out_file.read_bytes() == valid_png

    meta_file = out_file.with_suffix(".json")
    assert meta_file.exists()
    meta_data = json.loads(meta_file.read_text(encoding="utf-8"))
    assert meta_data["candidate_id"] == "candidate_01"

    # 2. Second run caches
    res2 = runner.generate_candidate("candidate_01", force=False)
    assert res2["status"] == "cached"
    assert mock_client.generate_image.call_count == 1  # No additional API call
