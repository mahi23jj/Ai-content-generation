"""Unit and integration tests for Kaggle bundle export and video import pipeline.

Module: tests/test_video.py
"""

import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import pytest

from pipeline.export_kaggle_bundle import build_bundle_manifest, export_kaggle_bundle
from pipeline.video_import import (
    VideoImporter,
    compute_video_cache_key,
    probe_video_file,
)


def test_build_bundle_manifest():
    """Verify that bundle manifest correctly reflects all 9 storyboard shots."""
    manifest = build_bundle_manifest()
    assert manifest["project_title"] == "The Two Medicines"
    assert manifest["total_shots"] == 9
    assert len(manifest["shots"]) == 9

    shot1 = manifest["shots"][0]
    assert shot1["shot_id"] == "shot_01"
    assert shot1["scene_id"] == "scene_01"
    assert "Slow cinematic camera movement" in shot1["motion_prompt"]
    assert shot1["recommended_frames"] == 81
    assert shot1["recommended_fps"] == 16
    assert len(shot1["keyframe_sha256"]) == 64


def test_export_kaggle_bundle(tmp_path):
    """Verify bundle packaging into folder and zip archive."""
    bundle_dir = tmp_path / "bundle"
    zip_path = tmp_path / "bundle.zip"

    out_zip = export_kaggle_bundle(
        output_dir=bundle_dir,
        zip_output_path=zip_path,
    )
    assert out_zip.exists()
    assert out_zip.stat().st_size > 1000

    # Verify zip contents
    with zipfile.ZipFile(out_zip, "r") as zf:
        names = zf.namelist()
        assert "keyframes_manifest.json" in names
        for i in range(1, 10):
            assert f"keyframes/shot_0{i}.png" in names


def test_compute_video_cache_key():
    """Verify deterministic cache key computation."""
    key1 = compute_video_cache_key(
        keyframe_sha256="abcdef123456",
        motion_prompt="Slow pan across the village.",
        model="Wan-AI/Wan2.2-TI2V-5B",
        seed=42001,
        params={"resolution": "1280*704", "fps": 16},
    )
    key2 = compute_video_cache_key(
        keyframe_sha256="abcdef123456",
        motion_prompt="Slow pan across the village.",
        model="Wan-AI/Wan2.2-TI2V-5B",
        seed=42001,
        params={"fps": 16, "resolution": "1280*704"},  # Different dict order
    )
    assert key1 == key2
    assert len(key1) == 64

    # Varying prompt changes key
    key3 = compute_video_cache_key(
        keyframe_sha256="abcdef123456",
        motion_prompt="Fast zoom into village.",
        model="Wan-AI/Wan2.2-TI2V-5B",
        seed=42001,
        params={"resolution": "1280*704", "fps": 16},
    )
    assert key1 != key3


def test_probe_video_file_invalid(tmp_path):
    """Verify probe rejects empty or non-existent files."""
    missing = tmp_path / "missing.mp4"
    valid, _, err = probe_video_file(missing)
    assert not valid
    assert "does not exist" in err

    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    valid, _, err = probe_video_file(empty)
    assert not valid
    assert "0 bytes" in err

    garbage = tmp_path / "garbage.mp4"
    garbage.write_bytes(b"NOT_A_VALID_MP4_FILE_HEADER")
    valid, _, err = probe_video_file(garbage)
    assert not valid


def test_import_single_video_and_caching(tmp_path):
    """Test importing a mock video and verifying cache hit behavior."""
    # Create fake MP4 file with ISO ftyp box
    fake_mp4 = tmp_path / "source_shot_01.mp4"
    # 4 bytes size (0x00000018), 'ftyp', 'isom', minor_version, compatible_brands...
    fake_header = b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00isomiso2avc1mp41" + b"\x00" * 1024
    fake_mp4.write_bytes(fake_header)

    videos_dir = tmp_path / "videos"
    manifest_path = videos_dir / ".cache_manifest.json"

    importer = VideoImporter(
        videos_dir=videos_dir,
        manifest_path=manifest_path,
    )

    # First import
    res1 = importer.import_single_video(
        video_source_path=fake_mp4,
        shot_identifier="shot_01",
    )
    assert res1["status"] == "imported"
    dest_video = videos_dir / "scene_01" / "shot_01.mp4"
    dest_json = videos_dir / "scene_01" / "shot_01.json"
    assert dest_video.exists()
    assert dest_json.exists()

    # Second import (Cache hit)
    res2 = importer.import_single_video(
        video_source_path=fake_mp4,
        shot_identifier="shot_01",
    )
    assert res2["status"] == "cached"

    # Force re-import
    res3 = importer.import_single_video(
        video_source_path=fake_mp4,
        shot_identifier="shot_01",
        force=True,
    )
    assert res3["status"] == "imported"


def test_import_from_archive(tmp_path):
    """Test batch importing from a simulated Kaggle output ZIP archive."""
    fake_header = b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00isomiso2avc1mp41" + b"\x00" * 1024

    zip_file = tmp_path / "the_two_medicines_videos.zip"
    with zipfile.ZipFile(zip_file, "w") as zf:
        zf.writestr("shot_01.mp4", fake_header)
        zf.writestr("shot_02.mp4", fake_header)
        zf.writestr("video_manifest.json", json.dumps({"shots": {"shot_01": {}, "shot_02": {}}}))

    videos_dir = tmp_path / "dest_videos"
    importer = VideoImporter(videos_dir=videos_dir, manifest_path=videos_dir / ".cache_manifest.json")

    results = importer.import_from_archive_or_directory(zip_file)
    assert "shot_01" in results["imported"]
    assert "shot_02" in results["imported"]
    # Shots 03-09 were not in the zip
    assert len(results["failed"]) == 7
