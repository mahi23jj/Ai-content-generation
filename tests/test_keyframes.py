"""Unit tests for Cloudflare FLUX.2 klein 4B client, prompt builder, and keyframe orchestrator.

Tests verify:
- Environment configuration & missing credentials handling
- Prompt construction & character filtering per shot
- Deterministic prompt generation
- Canonical cache-key stability
- Cache hit and miss behavior
- Force regeneration behavior
- Mocked image response validation (PNG, empty body, invalid bytes)
- API timeout and HTTP error handling (401, 403, 429)
- Output path generation
- Logging without secrets
- Dry-run behavior
- Single-shot generation orchestration
"""

from __future__ import annotations

import hashlib
import io
import json
import struct
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from pipeline.common import sanitize_params
from pipeline.image_generation import cloudflare_client
from pipeline.image_generation.cloudflare_client import (
    DEFAULT_MODEL,
    CloudflareAPIError,
    CloudflareAuthError,
    CloudflareFluxClient,
    CloudflareInvalidImageError,
    CloudflareQuotaError,
    CloudflareTimeoutError,
    get_cloudflare_credentials,
)
from pipeline.image_generation.prompt_builder import NO_TEXT_INSTRUCTION, PromptBuilder
from pipeline.keyframes import (
    KeyframeOrchestrator,
    compute_cache_key,
    load_manifest,
    save_manifest,
    validate_image_file,
)


def create_dummy_png_bytes(width: int = 1024, height: int = 576) -> bytes:
    """Create valid minimal PNG binary bytes with IHDR chunk."""
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    import zlib
    crc = zlib.crc32(b"IHDR" + ihdr_data)
    ihdr_chunk = struct.pack(">I", 13) + b"IHDR" + ihdr_data + struct.pack(">I", crc)
    # Minimal IDAT and IEND
    iend_chunk = struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND"))
    return b"\x89PNG\r\n\x1a\n" + ihdr_chunk + iend_chunk


# ---------------------------------------------------------------------------
# 1. Cloudflare Client Tests
# ---------------------------------------------------------------------------


def test_missing_credentials_raises_auth_error(monkeypatch):
    """Verify missing credentials raise CloudflareAuthError."""
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)

    with pytest.raises(CloudflareAuthError, match="CLOUDFLARE_ACCOUNT_ID"):
        get_cloudflare_credentials()

    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "fake_acc_123")
    with pytest.raises(CloudflareAuthError, match="CLOUDFLARE_API_TOKEN"):
        get_cloudflare_credentials()


def test_valid_credentials_resolved(monkeypatch):
    """Verify configured credentials are correctly resolved."""
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acc_999")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "tok_secret_888")

    acc, tok = get_cloudflare_credentials()
    assert acc == "acc_999"
    assert tok == "tok_secret_888"


def test_dotenv_credentials_are_loaded(monkeypatch, tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "CLOUDFLARE_ACCOUNT_ID=test_account\nCLOUDFLARE_API_TOKEN=test_token\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "")

    cloudflare_client._load_dotenv_file(env_file)

    assert get_cloudflare_credentials() == ("test_account", "test_token")


def test_client_successful_image_generation():
    """Verify client handles successful image binary response."""
    valid_png = create_dummy_png_bytes(1024, 576)
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.content = valid_png
    mock_resp.headers = {"Content-Type": "image/png"}

    mock_session = MagicMock()
    mock_session.post.return_value = mock_resp

    client = CloudflareFluxClient(
        account_id="test_acc",
        api_token="test_tok",
        session=mock_session,
    )

    img_bytes, meta = client.generate_image(prompt="test prompt", seed=42)
    assert img_bytes == valid_png
    assert meta["model"] == DEFAULT_MODEL
    assert meta["seed"] == 42
    assert meta["dimensions"]["width"] == 1024
    assert meta["dimensions"]["height"] == 576


def test_client_handles_json_base64_response():
    """Verify client decodes JSON base64 image responses."""
    import base64
    valid_png = create_dummy_png_bytes(1024, 576)
    b64_str = base64.b64encode(valid_png).decode("utf-8")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"Content-Type": "application/json"}
    mock_resp.json.return_value = {"result": {"image": b64_str}}
    mock_resp.content = b"irrelevant"

    mock_session = MagicMock()
    mock_session.post.return_value = mock_resp

    client = CloudflareFluxClient(account_id="acc", api_token="tok", session=mock_session)
    img_bytes, meta = client.generate_image(prompt="test")
    assert img_bytes == valid_png


def test_client_http_error_handling():
    """Verify client correctly maps 401, 429, 500, and timeout errors."""
    mock_session = MagicMock()

    # 401 Unauthorized
    resp_401 = MagicMock(status_code=401, text="Unauthorized token")
    mock_session.post.return_value = resp_401
    client = CloudflareFluxClient(account_id="acc", api_token="tok", session=mock_session)
    with pytest.raises(CloudflareAuthError, match="status 401"):
        client.generate_image(prompt="test")

    # 429 Rate Limit
    resp_429 = MagicMock(status_code=429, text="Rate limit exceeded")
    mock_session.post.return_value = resp_429
    with pytest.raises(CloudflareQuotaError, match="status 429"):
        client.generate_image(prompt="test")

    # 500 Server Error
    resp_500 = MagicMock(status_code=500, text="Internal Worker error")
    mock_session.post.return_value = resp_500
    with pytest.raises(CloudflareAPIError, match="HTTP 500"):
        client.generate_image(prompt="test")

    # Timeout
    mock_session.post.side_effect = requests.Timeout("Connection timed out")
    with pytest.raises(CloudflareTimeoutError, match="timed out"):
        client.generate_image(prompt="test")


def test_client_invalid_image_response():
    """Verify client rejects empty or corrupt image bytes."""
    mock_session = MagicMock()
    mock_resp = MagicMock(status_code=200, content=b"not an image at all", headers={})
    mock_session.post.return_value = mock_resp

    client = CloudflareFluxClient(account_id="acc", api_token="tok", session=mock_session)
    with pytest.raises(CloudflareInvalidImageError):
        client.generate_image(prompt="test")


# ---------------------------------------------------------------------------
# 2. Prompt Builder Tests
# ---------------------------------------------------------------------------


def test_prompt_builder_structure():
    """Verify prompt builder respects style_block + character_description + image_prompt ordering."""
    sample_sb = {
        "visual_style": {
            "genre": "Historical drama",
            "setting": "Rural Ethiopia",
            "visual_direction": "Cinematic realism",
            "mood": ["nostalgic", "serious"],
        },
        "characters": {
            "father": {"description": "Middle-aged farmer in off-white gabi"},
            "child": {"description": "Sick young infant child"},
        },
        "shots": [
            {
                "id": "scene_01",
                "shot_id": "shot_01",
                "image_prompt": "Establishing shot of the village.",
                "characters_visible": [],
            },
            {
                "id": "scene_02",
                "shot_id": "shot_02",
                "image_prompt": "Father tending sick child in bed.",
                "characters_visible": ["father", "child"],
            },
        ],
    }

    builder = PromptBuilder(sample_sb)

    # Shot with 0 characters
    shot1 = builder.build_prompt_for_shot_id("scene_01")
    assert shot1["character_description"] == ""
    assert "Establishing shot of the village." in shot1["final_prompt"]
    assert NO_TEXT_INSTRUCTION in shot1["final_prompt"]

    # Shot with 2 characters
    shot2 = builder.build_prompt_for_shot_id("scene_02")
    assert "Character (father): Middle-aged farmer in off-white gabi" in shot2["final_prompt"]
    assert "Character (child): Sick young infant child" in shot2["final_prompt"]
    assert "Father tending sick child in bed." in shot2["final_prompt"]

    # Verify deterministic ordering: style comes before character, character before image_prompt
    pos_style = shot2["final_prompt"].find("Historical drama set in Rural Ethiopia")
    pos_char = shot2["final_prompt"].find("Character (child):")
    pos_img = shot2["final_prompt"].find("Father tending sick child in bed.")
    assert pos_style < pos_char < pos_img


def test_prompt_builder_deterministic():
    """Verify that multiple builds produce byte-for-byte identical prompts."""
    builder = PromptBuilder()
    shot_a = builder.build_prompt_for_shot_id("scene_05")
    shot_b = builder.build_prompt_for_shot_id("scene_05")
    assert shot_a["final_prompt"] == shot_b["final_prompt"]


# ---------------------------------------------------------------------------
# 3. Cache Key & Orchestrator Tests
# ---------------------------------------------------------------------------


def test_cache_key_deterministic_and_canonical():
    """Verify cache key canonical ordering and sensitivity to changes."""
    k1 = compute_cache_key("prompt text", 42, "model_a", {"width": 1024, "height": 576})
    # Reversed dictionary insertion order must yield the exact same key
    k2 = compute_cache_key("prompt text", 42, "model_a", {"height": 576, "width": 1024})
    assert k1 == k2

    # Different seed -> different key
    k3 = compute_cache_key("prompt text", 43, "model_a", {"width": 1024, "height": 576})
    assert k1 != k3

    # Different prompt -> different key
    k4 = compute_cache_key("different prompt", 42, "model_a", {"width": 1024, "height": 576})
    assert k1 != k4

    # Different model -> different key
    k5 = compute_cache_key("prompt text", 42, "model_b", {"width": 1024, "height": 576})
    assert k1 != k5


def test_orchestrator_dry_run_makes_zero_api_calls(tmp_path):
    """Verify dry-run mode returns specification without invoking client."""
    mock_client = MagicMock()
    orchestrator = KeyframeOrchestrator(
        keyframes_dir=tmp_path / "keyframes",
        client=mock_client,
    )

    res = orchestrator.generate_shot("scene_01", dry_run=True)
    assert res["status"] == "dry_run"
    assert "cache_key" in res
    assert mock_client.generate_image.call_count == 0


def test_candidate_02_metadata_and_image_drive_father_shots(tmp_path):
    default_orchestrator = KeyframeOrchestrator(keyframes_dir=tmp_path / "default")
    assert default_orchestrator.reference_image_path.name == "candidate_02.png"
    assert default_orchestrator.reference_config_path.name == "candidate_02.json"

    reference_image = tmp_path / "candidate_02.png"
    reference_image.write_bytes(b"candidate-02-reference")
    reference_config = tmp_path / "candidate_02.json"
    reference_config.write_text(
        json.dumps({
            "candidate_id": "candidate_02",
            "name": "Dignified Village Elder",
            "difference": "early-40s father with a neat black beard and white netela",
        }),
        encoding="utf-8",
    )
    mock_client = MagicMock()
    mock_client.generate_image.return_value = (
        create_dummy_png_bytes(),
        {"model": DEFAULT_MODEL, "seed": 42002},
    )
    orchestrator = KeyframeOrchestrator(
        keyframes_dir=tmp_path / "keyframes",
        client=mock_client,
        reference_image_path=reference_image,
        reference_config_path=reference_config,
    )

    spec = orchestrator.build_shot_spec("scene_02")
    assert "Dignified Village Elder" in spec["prompt"]
    assert "white netela" in spec["prompt"]
    assert spec["reference_image_sha256"] == hashlib.sha256(reference_image.read_bytes()).hexdigest()

    with patch("pipeline.keyframes_orchestrator.log_call"):
        result = orchestrator.generate_shot("scene_02")
    assert result["status"] == "success"
    assert mock_client.generate_image.call_args.kwargs["image_bytes_ref"] == b"candidate-02-reference"

    reference_image.write_bytes(b"different-reference")
    changed_spec = orchestrator.build_shot_spec("scene_02")
    assert changed_spec["cache_key"] != spec["cache_key"]


def test_orchestrator_single_shot_generation_and_caching(tmp_path):
    """Verify single shot generation, image writing, companion metadata, and second-run caching."""
    valid_png = create_dummy_png_bytes(1024, 576)
    mock_client = MagicMock()
    mock_client.generate_image.return_value = (valid_png, {"model": DEFAULT_MODEL, "seed": 42001})

    keyframes_dir = tmp_path / "keyframes"
    orchestrator = KeyframeOrchestrator(
        keyframes_dir=keyframes_dir,
        client=mock_client,
    )

    # 1. First run: generates and writes to disk
    with patch("pipeline.keyframes_orchestrator.log_call"):
        res1 = orchestrator.generate_shot("scene_01", force=False)
    assert res1["status"] == "success"
    assert mock_client.generate_image.call_count == 1

    img_file = Path(res1["output_path"])
    assert img_file.exists()
    assert img_file.read_bytes() == valid_png

    meta_file = img_file.with_suffix(".json")
    assert meta_file.exists()
    meta_data = json.loads(meta_file.read_text(encoding="utf-8"))
    assert meta_data["shot_id"] == "shot_01"
    assert meta_data["model"] == DEFAULT_MODEL

    # 2. Second run: cache hit, zero API calls
    with patch("pipeline.keyframes_orchestrator.log_call"):
        res2 = orchestrator.generate_shot("scene_01", force=False)
    assert res2["status"] == "cached"
    assert mock_client.generate_image.call_count == 1  # Still 1, not 2

    # 3. Third run with force=True: regenerates
    with patch("pipeline.keyframes_orchestrator.log_call"):
        res3 = orchestrator.generate_shot("scene_01", force=True)
    assert res3["status"] == "success"
    assert mock_client.generate_image.call_count == 2


def test_sanitize_params_never_leaks_tokens():
    """Verify parameter sanitizer strips tokens, credentials, and API keys."""
    dirty_params = {
        "CLOUDFLARE_API_TOKEN": "secret_token_value",
        "account_id": "acc_123",
        "api_key": "secret_key",
        "user_credential": "password123",
        "width": 1024,
        "height": 576,
        "nested": {
            "token": "nested_secret",
            "seed": 42,
        },
    }

    clean = sanitize_params(dirty_params)
    assert "CLOUDFLARE_API_TOKEN" not in clean
    assert "api_key" not in clean
    assert "user_credential" not in clean
    assert clean["width"] == 1024
    assert clean["nested"]["seed"] == 42
    assert "token" not in clean["nested"]
