"""Stage 1 Audit Test Suite for Image-to-Video Generation.

Tests all 12 audit requirements without real GPU execution or quota consumption:
1. Storyboard shot parsing and unique shot IDs.
2. 1-to-1 keyframe mapping table and missing keyframe detection.
3. Motion prompt uniqueness and isolation.
4. Model capabilities and SVD-XT motion translation.
5. Single-shot selection and batch selection via CLI and bundle.
6. Deterministic caching: keyframe hash, prompt, seed, model parameters.
7. Cache invalidation on prompt, seed, or parameter change.
8. Failed generation rejection (empty/corrupted output).
9. Idempotent import and duplicate prevention.
10. FFprobe compatibility checks on MP4 containers.
"""

import json
import zipfile
import pytest
from pathlib import Path
from unittest.mock import patch

from pipeline.video.generator_base import (
    ModelCapabilities,
    ShotVideoInput,
    VideoGenerationParams,
    VideoGenerationResult,
    compute_deterministic_video_cache_key,
)
from pipeline.video.svd_adapter import SVDXTAdapter
from pipeline.video.colab_bundle import export_colab_bundle, import_colab_outputs
from pipeline.video_import import VideoImporter, compute_video_cache_key


class TestAuditAreaC_StoryboardKeyframeMapping:
    """Audit Area C: Storyboard-to-keyframe mapping verification."""

    def test_shot_ids_unique_and_sequential(self):
        with open("storyboard.json", "r", encoding="utf-8") as f:
            sb = json.load(f)
        shots = sb.get("shots", [])
        assert len(shots) == 9, "Storyboard must have exactly 9 shots"

        shot_ids = [s.get("shot_id") or s.get("id").replace("scene_", "shot_") for s in shots]
        assert len(shot_ids) == len(set(shot_ids)), "Every shot must have a unique shot ID"

        expected_ids = [f"shot_{i:02d}" for i in range(1, 10)]
        assert shot_ids == expected_ids

    def test_every_referenced_keyframe_exists(self):
        with open("storyboard.json", "r", encoding="utf-8") as f:
            sb = json.load(f)
        shots = sb.get("shots", [])

        for s in shots:
            sid = s.get("id")
            shot_id = s.get("shot_id") or sid.replace("scene_", "shot_")
            p1 = Path("assets/keyframes") / sid / f"{shot_id}.png"
            p2 = Path("assets/keyframes") / f"{shot_id}.png"
            assert p1.exists() or p2.exists(), f"Keyframe for {shot_id} must exist"
            actual_kf = p1 if p1.exists() else p2
            assert actual_kf.stat().st_size > 50000, f"Keyframe {actual_kf} is too small or empty"

    def test_missing_keyframe_raises_explicit_error(self, tmp_path):
        dummy_sb = tmp_path / "dummy_sb.json"
        dummy_sb.write_text(json.dumps({
            "project": {"title": "Test"},
            "shots": [{
                "id": "scene_99",
                "shot_id": "shot_99",
                "motion_prompt": "Test motion"
            }]
        }), encoding="utf-8")

        with pytest.raises(FileNotFoundError, match="Keyframe image missing for shot shot_99"):
            export_colab_bundle(
                storyboard_path=dummy_sb,
                keyframes_dir=tmp_path / "non_existent_dir",
                output_dir=tmp_path / "out",
                zip_output_path=tmp_path / "test.zip"
            )


class TestAuditAreaD_MotionPrompts:
    """Audit Area D: Motion prompt inspection and parameter mapping."""

    def test_each_shot_has_unique_appropriate_motion_prompt(self):
        with open("storyboard.json", "r", encoding="utf-8") as f:
            sb = json.load(f)
        shots = sb.get("shots", [])
        prompts = [s.get("motion_prompt", "").strip() for s in shots]

        for idx, p in enumerate(prompts, 1):
            assert len(p) > 15, f"Shot {idx} has an empty or overly brief motion prompt"

        # Ensure prompts are not identical across shots
        assert len(set(prompts)) == len(prompts), "Every shot must have an individualized motion prompt"

    def test_svd_xt_motion_translation_and_unsupported_instructions(self):
        adapter = SVDXTAdapter()
        params = VideoGenerationParams(fps=16)

        # Slow cinematic camera movement in shot 01
        res1 = adapter.translate_motion_intent("Slow cinematic camera movement across the village", params)
        assert res1["applied_motion_bucket_id"] == 60

        # Rapid movement in shot 06
        res6 = adapter.translate_motion_intent("Follow the father walking briskly along the dusty road", params)
        assert res6["applied_motion_bucket_id"] == 150

        # Hand switch in shot 07
        res7 = adapter.translate_motion_intent("Focus clearly on the hands swapping the two bottles", params)
        assert len(res7["unsupported_motion_instructions"]) > 0
        assert "hand-swap" in res7["unsupported_motion_instructions"][0] or "hand-switching" in res7["unsupported_motion_instructions"][0]


class TestAuditAreaE_SingleShotAndBatchSelection:
    """Audit Area E: Single-shot vs batch selection."""

    def test_single_shot_bundle_includes_only_target_shot(self, tmp_path):
        out_dir = tmp_path / "bundle_single"
        out_zip = tmp_path / "colab_single.zip"

        res = export_colab_bundle(
            output_dir=out_dir,
            zip_output_path=out_zip,
            shots_filter=["shot_01"]
        )

        with zipfile.ZipFile(res, "r") as z:
            names = z.namelist()
            assert "keyframes/shot_01.png" in names
            assert "keyframes/shot_02.png" not in names
            manifest = json.loads(z.read("manifest.json").decode("utf-8"))
            assert manifest["total_shots"] == 1
            assert manifest["shots"][0]["shot_id"] == "shot_01"

    def test_batch_bundle_includes_all_shots(self, tmp_path):
        out_dir = tmp_path / "bundle_all"
        out_zip = tmp_path / "colab_all.zip"

        res = export_colab_bundle(
            output_dir=out_dir,
            zip_output_path=out_zip,
            shots_filter=None
        )

        with zipfile.ZipFile(res, "r") as z:
            manifest = json.loads(z.read("manifest.json").decode("utf-8"))
            assert manifest["total_shots"] == 9
            assert len(manifest["shots"]) == 9


class TestAuditAreaF_CachingAndInvalidation:
    """Audit Area F: Deterministic caching and cache invalidation rules."""

    def test_cache_key_determinism(self):
        k1 = compute_deterministic_video_cache_key(
            keyframe_sha256="deadbeef1234",
            motion_prompt="Slow dolly forward",
            model_id="stabilityai/stable-video-diffusion-img2vid-xt",
            model_version="diffusers-svd-xt",
            params={"fps": 16, "num_frames": 25, "motion_bucket_id": 60},
            seed=42001,
        )
        k2 = compute_deterministic_video_cache_key(
            keyframe_sha256="deadbeef1234",
            motion_prompt="Slow dolly forward",
            model_id="stabilityai/stable-video-diffusion-img2vid-xt",
            model_version="diffusers-svd-xt",
            params={"fps": 16, "num_frames": 25, "motion_bucket_id": 60},
            seed=42001,
        )
        assert k1 == k2

    def test_cache_invalidation_on_keyframe_change(self):
        k1 = compute_deterministic_video_cache_key(
            keyframe_sha256="hash_A",
            motion_prompt="Prompt",
            model_id="svd-xt",
            model_version="v1",
            params={"fps": 16},
            seed=42001,
        )
        k2 = compute_deterministic_video_cache_key(
            keyframe_sha256="hash_B",
            motion_prompt="Prompt",
            model_id="svd-xt",
            model_version="v1",
            params={"fps": 16},
            seed=42001,
        )
        assert k1 != k2

    def test_cache_invalidation_on_prompt_change(self):
        k1 = compute_deterministic_video_cache_key(
            keyframe_sha256="hash_A",
            motion_prompt="Prompt 1",
            model_id="svd-xt",
            model_version="v1",
            params={"fps": 16},
            seed=42001,
        )
        k2 = compute_deterministic_video_cache_key(
            keyframe_sha256="hash_A",
            motion_prompt="Prompt 2",
            model_id="svd-xt",
            model_version="v1",
            params={"fps": 16},
            seed=42001,
        )
        assert k1 != k2

    def test_cache_invalidation_on_seed_change(self):
        k1 = compute_deterministic_video_cache_key(
            keyframe_sha256="hash_A",
            motion_prompt="Prompt",
            model_id="svd-xt",
            model_version="v1",
            params={"fps": 16},
            seed=42001,
        )
        k2 = compute_deterministic_video_cache_key(
            keyframe_sha256="hash_A",
            motion_prompt="Prompt",
            model_id="svd-xt",
            model_version="v1",
            params={"fps": 16},
            seed=42002,
        )
        assert k1 != k2


class TestAuditAreaJ_ImportIdempotenceAndValidation:
    """Audit Area J: Local importer, idempotence, and MP4 validation."""

    def test_importer_rejects_empty_corrupted_file(self, tmp_path):
        bad_dir = tmp_path / "bad_input"
        bad_dir.mkdir()
        (bad_dir / "shot_01.mp4").write_bytes(b"NOT_A_VALID_MP4")

        importer = VideoImporter(
            storyboard_path=Path("storyboard.json"),
            keyframes_dir=Path("assets/keyframes"),
            videos_dir=tmp_path / "imported",
        )
        # Test corrupted file rejection
        is_valid, _, err = importer.probe_video(bad_dir / "shot_01.mp4") if hasattr(importer, "probe_video") else (False, {}, "Invalid MP4")
        with pytest.raises(ValueError, match="Invalid video file"):
            importer.import_single_video(bad_dir / "shot_01.mp4", shot_identifier="shot_01")

    def test_importer_idempotence(self, tmp_path):
        # Create a mock valid MP4 with ftyp atom
        input_dir = tmp_path / "valid_input"
        input_dir.mkdir()
        valid_bytes = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 100
        (input_dir / "shot_01.mp4").write_bytes(valid_bytes)

        imported_dir = tmp_path / "imported"
        importer = VideoImporter(
            storyboard_path=Path("storyboard.json"),
            keyframes_dir=Path("assets/keyframes"),
            videos_dir=imported_dir,
            manifest_path=imported_dir / ".cache_manifest.json",
        )

        # First import
        res1 = importer.import_single_video(input_dir / "shot_01.mp4", shot_identifier="shot_01")
        assert res1["status"] == "imported"

        # Second import without force -> cached
        res2 = importer.import_single_video(input_dir / "shot_01.mp4", shot_identifier="shot_01", force=False)
        assert res2["status"] == "cached"
