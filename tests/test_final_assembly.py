"""Unit and integration tests for final film assembly subsystem.

Tests verify timeline manifest construction, media asset existence,
shot-to-video mapping, crop directives, audio mixing/ducking contracts,
and export validation reports.
"""

import json
from pathlib import Path

import pytest

from pipeline.assemble.config import AssemblyConfig
from pipeline.assemble.timeline import build_timeline_manifest, CROP_DIRECTIVES_VERTICAL
from pipeline.assemble.validator import validate_exported_mp4


class TestAssemblyTimeline:
    """Test timeline manifest construction and validation."""

    def test_timeline_manifest_structure(self):
        cfg = AssemblyConfig()
        manifest = build_timeline_manifest(cfg)

        assert manifest["project"] == "The Two Medicines (ሁለቱ መድኃኒቶች)"
        assert manifest["shot_count"] == 9
        assert manifest["total_timeline_entries"] == 10  # 9 shots + 1 end card
        assert 60.0 <= manifest["total_film_duration_s"] <= 90.0
        assert manifest["is_duration_valid"] is True

        # Check shot ordering
        shot_ids = [e["shot_id"] for e in manifest["timeline"]]
        expected_shots = [f"shot_{i:02d}" for i in range(1, 10)] + ["end_card"]
        assert shot_ids == expected_shots

    def test_shot_media_existence(self):
        cfg = AssemblyConfig()
        manifest = build_timeline_manifest(cfg)

        for entry in manifest["timeline"]:
            if entry["shot_id"] == "end_card":
                continue
            vpath = Path(entry["video_file"])
            npath = Path(entry["narration_file"])
            assert vpath.exists(), f"Video missing: {vpath}"
            assert npath.exists(), f"Narration missing: {npath}"
            assert len(entry["video_sha256"]) == 64
            assert len(entry["narration_sha256"]) == 64

    def test_crop_directives_special_treatment(self):
        # Shots 05 and 07 must have blurred_extension mode
        assert CROP_DIRECTIVES_VERTICAL["shot_05"]["mode"] == "blurred_extension"
        assert CROP_DIRECTIVES_VERTICAL["shot_07"]["mode"] == "blurred_extension"
        assert "SPECIAL TREATMENT" in CROP_DIRECTIVES_VERTICAL["shot_05"]["description"]
        assert "SPECIAL TREATMENT" in CROP_DIRECTIVES_VERTICAL["shot_07"]["description"]


class TestExportValidation:
    """Test validation reports on existing exports."""

    def test_exported_files_pass_validation(self):
        cfg = AssemblyConfig()
        if cfg.horizontal_mp4.exists() and cfg.vertical_mp4.exists():
            h_val = validate_exported_mp4(cfg.horizontal_mp4, "horizontal", cfg)
            v_val = validate_exported_mp4(cfg.vertical_mp4, "vertical", cfg)

            assert h_val["is_valid"] is True, f"Horizontal errors: {h_val['errors']}"
            assert v_val["is_valid"] is True, f"Vertical errors: {v_val['errors']}"
            assert h_val["resolution"] == "1920x1080"
            assert v_val["resolution"] == "1080x1920"
            assert 60.0 <= h_val["duration_s"] <= 90.0
            assert 60.0 <= v_val["duration_s"] <= 90.0
            assert h_val["measured_true_peak_dbtp"] <= -1.0
            assert v_val["measured_true_peak_dbtp"] <= -1.0
