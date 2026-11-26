"""Cloudflare Workers AI client for FLUX.2 klein 4B image generation.

Module: pipeline/image_generation/cloudflare_client.py
Model: @cf/black-forest-labs/flux-2-klein-4b

Provides a secure, robust HTTP client for Cloudflare Workers AI text-to-image API.
Guarantees that credentials (CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID) are read
from environment variables and never logged or exposed.
"""

from __future__ import annotations

import io
import json
import logging
import os
import struct
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import requests

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
CLOUDFLARE_API_BASE = "https://api.cloudflare.com/client/v4/accounts"


def _load_dotenv_file(dotenv_path: Path) -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    for name in ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"):
        if not os.environ.get(name, "").strip():
            os.environ.pop(name, None)
    load_dotenv(dotenv_path=dotenv_path)


_load_dotenv_file(Path(__file__).resolve().parents[2] / ".env")


class CloudflareAPIError(Exception):
    """Base exception for Cloudflare API errors."""

    def __init__(self, message: str, status_code: Optional[int] = None, response_body: Optional[str] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class CloudflareAuthError(CloudflareAPIError):
    """Raised when authentication fails (401/403) or credentials are missing."""


class CloudflareQuotaError(CloudflareAPIError):
    """Raised when rate limits or quotas are exceeded (429)."""


class CloudflareTimeoutError(CloudflareAPIError):
    """Raised when request times out."""


class CloudflareInvalidImageError(CloudflareAPIError):
    """Raised when returned data is not a valid decodable image."""


def get_cloudflare_credentials() -> Tuple[str, str]:
    """Retrieve Cloudflare credentials from environment variables without exposing them."""
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    api_token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()

    if not account_id:
        raise CloudflareAuthError(
            "CLOUDFLARE_ACCOUNT_ID environment variable is not set. "
            "Please configure CLOUDFLARE_ACCOUNT_ID in your environment or .env file."
        )
    if not api_token:
        raise CloudflareAuthError(
            "CLOUDFLARE_API_TOKEN environment variable is not set. "
            "Please configure CLOUDFLARE_API_TOKEN in your environment or .env file."
        )

    return account_id, api_token


class CloudflareFluxClient:
    """Client for Cloudflare Workers AI FLUX.2 klein 4B text-to-image model."""

    def __init__(
        self,
        account_id: Optional[str] = None,
        api_token: Optional[str] = None,
        model: str = DEFAULT_MODEL,
        timeout_seconds: float = 60.0,
        session: Optional[requests.Session] = None,
    ):
        self._explicit_account_id = account_id
        self._explicit_api_token = api_token
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.session = session or requests.Session()

    def _resolve_credentials(self) -> Tuple[str, str]:
        if self._explicit_account_id and self._explicit_api_token:
            return self._explicit_account_id, self._explicit_api_token
        return get_cloudflare_credentials()

    def generate_image(
        self,
        prompt: str,
        seed: Optional[int] = None,
        num_steps: Optional[int] = None,
        guidance: Optional[float] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        image_bytes_ref: Optional[bytes] = None,
        extra_params: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bytes, Dict[str, Any]]:
        """Call Cloudflare Workers AI FLUX.2 klein 4B model to generate an image.

        Args:
            prompt: Text prompt for image generation.
            seed: Optional integer random seed for deterministic generation.
            num_steps: Optional inference steps.
            guidance: Optional guidance scale.
            width: Optional image width.
            height: Optional image height.
            image_bytes_ref: Optional reference image bytes for visual conditioning.
            extra_params: Additional model-specific parameters.

        Returns:
            Tuple of (image_bytes, metadata_dict).

        Raises:
            CloudflareAuthError: If credentials are invalid or missing.
            CloudflareQuotaError: If rate limits or quotas are hit (429).
            CloudflareTimeoutError: On network or read timeout.
            CloudflareInvalidImageError: If the response is not a decodable image.
            CloudflareAPIError: On other HTTP errors.
        """
        account_id, api_token = self._resolve_credentials()

        endpoint_url = f"{CLOUDFLARE_API_BASE}/{account_id}/ai/run/{self.model}"

        # FLUX.2 klein 4B requires multipart/form-data rather than application/json.
        # Construct multipart form fields
        form_data: Dict[str, Any] = {"prompt": prompt}
        if seed is not None:
            form_data["seed"] = str(seed)
        if width is not None:
            form_data["width"] = str(width)
        if height is not None:
            form_data["height"] = str(height)
        if guidance is not None:
            form_data["guidance"] = str(guidance)
        if extra_params:
            for k, v in extra_params.items():
                if v is not None:
                    form_data[k] = str(v)

        files_data = None
        if image_bytes_ref:
            files_data = {"image": ("reference.png", image_bytes_ref, "image/png")}

        headers = {
            "Authorization": f"Bearer {api_token}",
            # Note: Do not set Content-Type header manually; requests sets multipart/form-data with proper boundary
        }

        max_safety_retries = 3
        current_seed = seed
        response = None
        start_time = time.perf_counter()

        for attempt in range(max_safety_retries):
            if current_seed is not None:
                form_data["seed"] = str(current_seed)

            attempt_start = time.perf_counter()
            try:
                response = self.session.post(
                    endpoint_url,
                    headers=headers,
                    data=form_data,
                    files=files_data,
                    timeout=self.timeout_seconds,
                )
            except requests.Timeout as e:
                latency = time.perf_counter() - attempt_start
                raise CloudflareTimeoutError(
                    f"Request to Cloudflare Workers AI timed out after {latency:.2f}s: {e}"
                ) from e
            except requests.RequestException as e:
                raise CloudflareAPIError(f"Cloudflare network request failed: {e}") from e

            # Check for safety filter false positive (code 3030)
            if response.status_code == 400 and ("3030" in response.text or "flagged" in response.text.lower()):
                if attempt < max_safety_retries - 1:
                    new_seed = (current_seed + 107 + attempt * 37) if current_seed is not None else 42100 + attempt * 19
                    logger.warning(
                        "[SAFETY FLAG 3030] Output flagged by Cloudflare safety filter for seed %s. "
                        "Retrying (attempt %d/%d) with jittered seed %s...",
                        current_seed, attempt + 2, max_safety_retries, new_seed
                    )
                    current_seed = new_seed
                    time.sleep(1.0)
                    continue

            # If not a safety retry situation, break out of retry loop
            break

        latency = time.perf_counter() - start_time

        # Handle HTTP Status codes
        if response.status_code == 401 or response.status_code == 403:
            raise CloudflareAuthError(
                f"Cloudflare authentication failed (status {response.status_code}). Verify CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN.",
                status_code=response.status_code,
                response_body=response.text[:200],
            )
        if response.status_code == 429:
            raise CloudflareQuotaError(
                f"Cloudflare Workers AI rate limit or quota exceeded (status 429): {response.text[:200]}",
                status_code=429,
                response_body=response.text[:200],
            )
        if response.status_code != 200:
            raise CloudflareAPIError(
                f"Cloudflare Workers AI returned HTTP {response.status_code}: {response.text[:400]}",
                status_code=response.status_code,
                response_body=response.text[:400],
            )

        content_type = response.headers.get("Content-Type", "")
        raw_bytes = response.content

        if not raw_bytes:
            raise CloudflareInvalidImageError("Cloudflare returned an empty response body.")

        # Some Workers AI endpoints return JSON with base64 image or binary image directly
        image_bytes: bytes
        if "application/json" in content_type:
            try:
                data = response.json()
                if "result" in data and isinstance(data["result"], dict) and "image" in data["result"]:
                    import base64
                    image_bytes = base64.b64decode(data["result"]["image"])
                elif "image" in data:
                    import base64
                    image_bytes = base64.b64decode(data["image"])
                else:
                    raise CloudflareInvalidImageError(
                        f"JSON response did not contain expected 'image' or 'result.image' key: {list(data.keys())}"
                    )
            except Exception as e:
                raise CloudflareInvalidImageError(f"Failed to parse JSON image response: {e}") from e
        else:
            image_bytes = raw_bytes

        # Validate that bytes decode to a valid image
        width_px = width or 1024
        height_px = height or 576
        img_format = "PNG"

        if HAS_PIL:
            try:
                with Image.open(io.BytesIO(image_bytes)) as img:
                    img.verify()
                    img_format = img.format or "PNG"
                    width_px, height_px = img.size
            except Exception as e:
                raise CloudflareInvalidImageError(f"Returned bytes are not a valid decodable image: {e}") from e
        else:
            # Fallback pure-python image header validation
            if len(image_bytes) >= 24 and image_bytes[:8] == b"\x89PNG\r\n\x1a\n":
                img_format = "PNG"
                width_px, height_px = struct.unpack(">II", image_bytes[16:24])
            elif len(image_bytes) >= 10 and image_bytes[:2] == b"\xff\xd8":
                img_format = "JPEG"
            elif len(image_bytes) >= 12 and image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
                img_format = "WEBP"
            else:
                raise CloudflareInvalidImageError("Returned bytes do not contain a recognized image header (PNG, JPEG, WEBP).")

        metadata: Dict[str, Any] = {
            "model": self.model,
            "seed": current_seed,
            "requested_seed": seed,
            "latency_s": round(latency, 3),
            "image_format": img_format,
            "dimensions": {"width": width_px, "height": height_px},
            "byte_size": len(image_bytes),
        }

        return image_bytes, metadata
