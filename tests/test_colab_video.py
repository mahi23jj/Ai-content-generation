"""Unit tests for model-agnostic video generation and Google Colab integration.

Verifies:
1. VideoGenerator interface and SVDXTAdapter capabilities, validation, and translation.
2. Deterministic cache key computation.
3. Colab input packaging (export_colab_bundle) with shot filtering and manifests.
4. Colab output ingestion (import_colab_outputs) with mock MP4 files and metadata.
Zero GPU quota consumed, zero model weights downloaded.
"""

import json
import zipfile
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

from pipeline.video.generator_base import (
    ModelCapabilities,
    ShotVideoInput,
    VideoGenerationParams,
    VideoGenerationResult,
    VideoGenerator,
    compute_deterministic_video_cache_key,
)
from pipeline.video.svd_adapter import SVDXTAdapter
from pipeline.video.colab_bundle import export_colab_bundle, import_colab_outputs


class TestModelAgnosticInterface:
    def test_svd_capabilities(self):
        adapter = SVDXTAdapter()
        caps = adapter.get_capabilities()
        assert isinstance(caps, ModelCapabilities)
        assert caps.model_id == "stabilityai/stable-video-diffusion-img2vid-xt"
        assert (1024, 576) in caps.supported_resolutions
        assert caps.supports_text_motion_prompt is False
        assert caps.supports_image_conditioning is True
        assert len(caps.memory_optimizations) >= 2
        assert len(caps.known_limitations) >= 3

    def test_svd_motion_translation(self):
        adapter = SVDXTAdapter()
        params = VideoGenerationParams(fps=16, motion_bucket_id=None)

        # Gentle motion
        res_gentle = adapter.translate_motion_intent("Slow and gentle dolly forward", params)
        assert res_gentle["applied_motion_bucket_id"] == 60

        # Urgent / brisk motion
        res_brisk = adapter.translate_motion_intent("Ato Wolde walks briskly and urgently", params)
        assert res_brisk["applied_motion_bucket_id"] == 150

        # Unsupported instruction tracking
        res_complex = adapter.translate_motion_intent("Ato Wolde switches hands and camera pans right", params)
        assert len(res_complex["unsupported_motion_instructions"]) >= 2
        assert "Direct object hand-swap" in res_complex["unsupported_motion_instructions"][0] or "hand-switching" in res_complex["unsupported_motion_instructions"][0]

    def test_deterministic_cache_key(self):
        k1 = compute_deterministic_video_cache_key(
            keyframe_sha256="abc123hash",
            motion_prompt="Slow dolly forward",
            model_id="stabilityai/stable-video-diffusion-img2vid-xt",
            model_version="diffusers-svd-xt",
            params={"fps": 16, "num_frames": 25, "motion_bucket_id": 60},
            seed=42001,
        )
        k2 = compute_deterministic_video_cache_key(
            keyframe_sha256="abc123hash",
            motion_prompt="Slow dolly forward",
            model_id="stabilityai/stable-video-diffusion-img2vid-xt",
            model_version="diffusers-svd-xt",
            params={"fps": 16, "num_frames": 25, "motion_bucket_id": 60},
            seed=42001,
        )
        assert k1 == k2
        assert len(k1) == 64

        # Changing seed changes key
        k3 = compute_deterministic_video_cache_key(
            keyframe_sha256="abc123hash",
            motion_prompt="Slow dolly forward",
            model_id="stabilityai/stable-video-diffusion-img2vid-xt",
            model_version="diffusers-svd-xt",
            params={"fps": 16, "num_frames": 25, "motion_bucket_id": 60},
            seed=99999,
        )
        assert k1 != k3


class TestColabBundlePackaging:
    def test_export_colab_bundle_all_shots(self, tmp_path):
        out_dir = tmp_path / "bundle"
        out_zip = tmp_path / "colab_input.zip"

        res_zip = export_colab_bundle(
            output_dir=out_dir,
            zip_output_path=out_zip,
        )

        assert res_zip.exists()
        assert out_zip.stat().st_size > 0

        # Inspect extracted contents
        with zipfile.ZipFile(res_zip, "r") as z:
            names = z.namelist()
            assert "manifest.json" in names
            assert "prompts/motion_prompts.json" in names
            assert "keyframes/shot_01.png" in names
            assert "keyframes/shot_09.png" in names

            manifest_bytes = z.read("manifest.json")
            manifest = json.loads(manifest_bytes.decode("utf-8"))
            assert manifest["total_shots"] == 9
            assert len(manifest["shots"]) == 9

    def test_export_colab_bundle_filtered_shots(self, tmp_path):
        out_dir = tmp_path / "bundle_filtered"
        out_zip = tmp_path / "colab_single.zip"

        res_zip = export_colab_bundle(
            output_dir=out_dir,
            zip_output_path=out_zip,
            shots_filter=["shot_01"],
        )

        assert res_zip.exists()
        with zipfile.ZipFile(res_zip, "r") as z:
            names = z.namelist()
            assert "keyframes/shot_01.png" in names
            assert "keyframes/shot_02.png" not in names
            manifest = json.loads(z.read("manifest.json").decode("utf-8"))
            assert manifest["total_shots"] == 1
            assert manifest["shots"][0]["shot_id"] == "shot_01"


class TestColabOutputImport:
    def test_import_colab_mock_outputs(self, tmp_path):
        # Create a mock colab_output.zip
        colab_output_dir = tmp_path / "mock_colab_output"
        videos_dir = colab_output_dir / "videos"
        meta_dir = colab_output_dir / "metadata"
        videos_dir.mkdir(parents=True)
        meta_dir.mkdir(parents=True)

        # Mock MP4 container with ftyp atom
        mock_mp4_bytes = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 100
        (videos_dir / "shot_01.mp4").write_bytes(mock_mp4_bytes)

        meta = {
            "shot_id": "shot_01",
            "scene_id": "scene_01",
            "model": "stabilityai/stable-video-diffusion-img2vid-xt",
            "success": True,
            "elapsed_seconds": 18.5,
            "video_metrics": {
                "width": 1024,
                "height": 576,
                "fps": 16,
                "duration_s": 1.56,
            },
        }
        (meta_dir / "shot_01.json").write_text(json.dumps(meta), encoding="utf-8")

        mock_zip = tmp_path / "colab_output.zip"
        with zipfile.ZipFile(mock_zip, "w") as z:
            z.write(videos_dir / "shot_01.mp4", arcname="videos/shot_01.mp4")
            z.write(meta_dir / "shot_01.json", arcname="metadata/shot_01.json")

        dest_videos = tmp_path / "imported_videos"
        results = import_colab_outputs(
            archive_or_dir=mock_zip,
            videos_dest_dir=dest_videos,
            force=True,
        )

        assert len(results["imported"]) == 1
        assert (dest_videos / "scene_01" / "shot_01.mp4").exists()
        assert (dest_videos / "scene_01" / "shot_01.json").exists()
