"""Keyframe generation orchestrator for AI-Content Generation short film.

Module: pipeline/keyframes.py
Provider: Cloudflare Workers AI
Model: @cf/black-forest-labs/flux-2-klein-4b

Workflow:
1. Load and validate the storyboard.
2. Identify requested shot(s).
3. Build complete prompt (style_block + character_description + image_prompt).
4. Resolve model and generation parameters.
5. Calculate deterministic cache key from the prompt, generation parameters, and reference image.
6. Check whether matching valid result already exists on disk and manifest.
7. If needed, invoke Cloudflare Workers AI client.
8. Validate generated image format and decodability.
9. Save image to deterministic path under assets/keyframes/<scene_id>/shot_XX.png.
10. Record metadata to cache manifest and runs.jsonl via log_call().

Guarantees:
- Never exposes or logs secrets or API tokens.
- Supports dry-run mode (builds & displays prompt + cache key without API calls).
- Supports single-shot or selected-shots generation.
- Supports force regeneration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import struct
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Ensure pipeline and project root in sys.path
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.common import log_call
from pipeline.image_generation.cloudflare_client import (
    DEFAULT_MODEL,
    CloudflareAPIError,
    CloudflareAuthError,
    CloudflareFluxClient,
    CloudflareQuotaError,
    CloudflareTimeoutError,
)
from pipeline.image_generation.prompt_builder import PromptBuilder
from pipeline.validate import validate_storyboard

logger = logging.getLogger("pipeline.keyframes")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

DEFAULT_KEYFRAMES_DIR = PROJECT_ROOT / "assets" / "keyframes"
DEFAULT_MANIFEST_PATH = DEFAULT_KEYFRAMES_DIR / ".cache_manifest.json"
DEFAULT_CANDIDATE_02_IMAGE = PROJECT_ROOT / "assets" / "references" / "character_style" / "candidates" / "candidate_02.png"
DEFAULT_CANDIDATE_02_JSON = PROJECT_ROOT / "assets" / "references" / "character_style" / "candidates" / "candidate_02.json"


def compute_cache_key(
    prompt: str,
    seed: Optional[int],
    model: str,
    params: Optional[Dict[str, Any]] = None,
    reference_image_sha256: Optional[str] = None,
) -> str:
    """Compute deterministic SHA-256 cache key using canonical JSON serialization.

    Formula includes a reference-image SHA-256 when a reference image is used.

    Guarantees dictionary ordering cannot produce inconsistent hashes.
    """
    payload = {
        "model": str(model).strip(),
        "params": params or {},
        "prompt": str(prompt).strip(),
        "seed": seed,
    }
    if reference_image_sha256 is not None:
        payload["reference_image_sha256"] = reference_image_sha256
    canonical_repr = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical_repr.encode("utf-8")).hexdigest()


def load_manifest(manifest_path: Path) -> Dict[str, Any]:
    """Load cache manifest safely."""
    if manifest_path.exists():
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning("Failed reading manifest at %s: %e. Creating fresh manifest.", manifest_path, e)
    return {}


def save_manifest(manifest: Dict[str, Any], manifest_path: Path) -> None:
    """Save cache manifest safely."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)


def validate_image_file(image_path: Path) -> Tuple[bool, Optional[Tuple[int, int]], Optional[str]]:
    """Validate that image file exists and is decodable by PIL or recognized by binary headers."""
    if not image_path.exists() or image_path.stat().st_size == 0:
        return False, None, "File does not exist or has 0 bytes"
    
    if HAS_PIL:
        try:
            with Image.open(image_path) as img:
                img.verify()
            with Image.open(image_path) as img:
                size = img.size
                fmt = img.format
            return True, size, fmt
        except Exception as e:
            return False, None, f"Corrupted or invalid image: {e}"
    else:
        # Pure-Python header validation
        try:
            with open(image_path, "rb") as f:
                header = f.read(32)
            if len(header) >= 24 and header[:8] == b"\x89PNG\r\n\x1a\n":
                w, h = struct.unpack(">II", header[16:24])
                return True, (w, h), "PNG"
            elif len(header) >= 10 and header[:2] == b"\xff\xd8":
                return True, (1024, 576), "JPEG"
            elif len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
                return True, (1024, 576), "WEBP"
            return False, None, "Unrecognized image format"
        except Exception as e:
            return False, None, f"Could not read image file: {e}"


class KeyframeOrchestrator:
    """Coordinates keyframe generation, caching, and validation for storyboard shots."""

    def __init__(
        self,
        storyboard_path: Optional[Path] = None,
        keyframes_dir: Optional[Path] = None,
        model: str = DEFAULT_MODEL,
        client: Optional[CloudflareFluxClient] = None,
        reference_image_path: Optional[Path] = None,
        reference_config_path: Optional[Path] = None,
    ):
        self.storyboard_path = storyboard_path or PROJECT_ROOT / "storyboard.json"
        self.keyframes_dir = keyframes_dir or DEFAULT_KEYFRAMES_DIR
        self.manifest_path = self.keyframes_dir / ".cache_manifest.json"
        self.model = model
        self.client = client
        self.reference_image_path = reference_image_path or DEFAULT_CANDIDATE_02_IMAGE
        self.reference_config_path = reference_config_path or DEFAULT_CANDIDATE_02_JSON
        self.prompt_builder = PromptBuilder(
            self.storyboard_path,
            style_config_path=PROJECT_ROOT / "config" / "character_and_style.json",
        )

        with open(self.storyboard_path, "r", encoding="utf-8") as f:
            self.storyboard = json.load(f)

        with open(self.reference_config_path, "r", encoding="utf-8") as f:
            self.reference_metadata = json.load(f)
        if not isinstance(self.reference_metadata, dict):
            raise ValueError(f"Reference metadata must be a JSON object: {self.reference_config_path}")
        if not isinstance(self.reference_metadata.get("difference"), str) or not self.reference_metadata["difference"].strip():
            raise ValueError(f"Reference metadata must include a non-empty 'difference' string: {self.reference_config_path}")

    def get_shot(self, shot_identifier: str) -> Dict[str, Any]:
        """Locate shot by id (e.g. 'scene_01') or shot_id (e.g. 'shot_01')."""
        for shot in self.storyboard.get("shots", []):
            if shot.get("id") == shot_identifier or shot.get("shot_id") == shot_identifier:
                return shot
        raise ValueError(f"Shot '{shot_identifier}' not found in storyboard.")

    def build_shot_spec(
        self,
        shot_identifier: str,
        extra_params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Prepare generation specification, prompt, parameters, output path, and cache key."""
        shot = self.get_shot(shot_identifier)
        scene_id = shot.get("id", "scene_unknown")
        shot_id = shot.get("shot_id", scene_id.replace("scene_", "shot_"))
        seed = shot.get("seed")

        prompt_info = self.prompt_builder.build_prompt_for_shot_id(scene_id)
        final_prompt = prompt_info["final_prompt"]
        father_visible = "father" in prompt_info.get("characters_visible", [])
        reference_image_sha256 = None
        if father_visible:
            if not self.reference_image_path.is_file():
                raise FileNotFoundError(f"Father reference image not found: {self.reference_image_path}")
            reference_image_sha256 = hashlib.sha256(self.reference_image_path.read_bytes()).hexdigest()
            reference_name = self.reference_metadata.get("name", "selected candidate")
            final_prompt = (
                f"{final_prompt} Maintain the father identity from {reference_name}: "
                f"{self.reference_metadata['difference']}"
            )

        # Default generation parameters
        params = {
            "num_steps": 25,
            "guidance": 3.5,
            "width": 1024,
            "height": 576,  # 16:9 base composition
        }
        if extra_params:
            params.update(extra_params)

        cache_key = compute_cache_key(
            prompt=final_prompt,
            seed=seed,
            model=self.model,
            params=params,
            reference_image_sha256=reference_image_sha256,
        )

        output_path = self.keyframes_dir / scene_id / f"{shot_id}.png"
        meta_path = self.keyframes_dir / scene_id / f"{shot_id}.json"

        return {
            "scene_id": scene_id,
            "shot_id": shot_id,
            "seed": seed,
            "prompt": final_prompt,
            "prompt_info": prompt_info,
            "reference_image_sha256": reference_image_sha256,
            "params": params,
            "cache_key": cache_key,
            "output_path": output_path,
            "meta_path": meta_path,
        }

    def generate_shot(
        self,
        shot_identifier: str,
        force: bool = False,
        dry_run: bool = False,
        extra_params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Generate keyframe image for a single shot with deterministic caching."""
        spec = self.build_shot_spec(shot_identifier, extra_params=extra_params)
        scene_id = spec["scene_id"]
        shot_id = spec["shot_id"]
        cache_key = spec["cache_key"]
        output_path: Path = spec["output_path"]
        meta_path: Path = spec["meta_path"]

        manifest = load_manifest(self.manifest_path)
        stored_entry = manifest.get(shot_id, {})

        # Handle Dry-Run
        if dry_run:
            logger.info("[DRY-RUN] Spec for %s (%s):", scene_id, shot_id)
            logger.info("  Model:     %s", self.model)
            logger.info("  Seed:      %s", spec["seed"])
            logger.info("  Cache Key: %s", cache_key)
            logger.info("  Prompt:    %s", spec["prompt"][:120] + "...")
            logger.info("  Output:    %s", output_path)
            return {
                "status": "dry_run",
                "scene_id": scene_id,
                "shot_id": shot_id,
                "cache_key": cache_key,
                "spec": spec,
            }

        # Check existing cached image
        if not force and output_path.exists() and stored_entry.get("cache_key") == cache_key:
            is_valid, size, fmt = validate_image_file(output_path)
            if is_valid:
                logger.info("[CACHE HIT] %s (%s) matches cache key %s. Skipping API call.", shot_id, scene_id, cache_key[:8])
                log_call(
                    stage="keyframe",
                    model=self.model,
                    params={
                        "shot_id": shot_id,
                        "scene_id": scene_id,
                        "cache_key": cache_key,
                        "dimensions": size,
                    },
                    seed=spec["seed"],
                    latency_s=0.0,
                    cost_usd=0.0,
                    status="cached",
                )
                return {
                    "status": "cached",
                    "scene_id": scene_id,
                    "shot_id": shot_id,
                    "output_path": str(output_path),
                    "cache_key": cache_key,
                    "dimensions": size,
                }

        # Generation required: invoke Cloudflare client
        logger.info("[GENERATING] %s (%s) with model %s (seed=%s)...", shot_id, scene_id, self.model, spec["seed"])
        client = self.client or CloudflareFluxClient(model=self.model)

        # Apply the selected father reference only when he is visible.
        ref_bytes = None
        has_father = "father" in spec.get("prompt_info", {}).get("characters_visible", [])
        if has_father:
            ref_bytes = self.reference_image_path.read_bytes()

        start_time = time.perf_counter()
        try:
            image_bytes, client_meta = client.generate_image(
                prompt=spec["prompt"],
                seed=spec["seed"],
                num_steps=spec["params"].get("num_steps"),
                guidance=spec["params"].get("guidance"),
                width=spec["params"].get("width"),
                height=spec["params"].get("height"),
                image_bytes_ref=ref_bytes,
            )
            latency = time.perf_counter() - start_time

            # Write image file
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(image_bytes)

            # Validate written file
            is_valid, size, fmt = validate_image_file(output_path)
            if not is_valid:
                raise CloudflareAPIError(f"Saved image validation failed: {fmt}")

            # Save companion metadata JSON
            metadata_record = {
                "scene_id": scene_id,
                "shot_id": shot_id,
                "model": self.model,
                "seed": spec["seed"],
                "cache_key": cache_key,
                "reference_image_sha256": spec["reference_image_sha256"],
                "params": spec["params"],
                "prompt": spec["prompt"],
                "latency_s": round(latency, 3),
                "dimensions": size,
                "format": fmt,
                "file_size_bytes": len(image_bytes),
            }
            with open(meta_path, "w", encoding="utf-8") as f_meta:
                json.dump(metadata_record, f_meta, indent=2)

            # Update cache manifest
            manifest[shot_id] = {
                "scene_id": scene_id,
                "cache_key": cache_key,
                "reference_image_sha256": spec["reference_image_sha256"],
                "output_path": str(output_path),
                "dimensions": size,
                "timestamp": time.time(),
            }
            save_manifest(manifest, self.manifest_path)

            log_call(
                stage="keyframe",
                model=self.model,
                params={
                    "shot_id": shot_id,
                    "scene_id": scene_id,
                    "cache_key": cache_key,
                    "dimensions": size,
                    "output_path": str(output_path),
                },
                seed=spec["seed"],
                latency_s=latency,
                cost_usd=None,
                status="success",
            )

            logger.info("[SUCCESS] Generated %s (%s, %dx%d, latency: %.2fs)", shot_id, fmt, size[0], size[1], latency)
            return {
                "status": "success",
                "scene_id": scene_id,
                "shot_id": shot_id,
                "output_path": str(output_path),
                "cache_key": cache_key,
                "dimensions": size,
                "latency_s": latency,
            }

        except Exception as e:
            latency = time.perf_counter() - start_time
            err_msg = str(e)
            logger.error("[ERROR] Keyframe generation failed for %s: %s", shot_id, err_msg)
            log_call(
                stage="keyframe",
                model=self.model,
                params={
                    "shot_id": shot_id,
                    "scene_id": scene_id,
                    "cache_key": cache_key,
                },
                seed=spec["seed"],
                latency_s=latency,
                cost_usd=0.0,
                status="failed",
                error=err_msg,
            )
            return {
                "status": "failed",
                "scene_id": scene_id,
                "shot_id": shot_id,
                "error": err_msg,
            }

    def generate_shots(
        self,
        shot_ids: Optional[List[str]] = None,
        force: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Generate keyframes for a list of shots or all storyboard shots."""
        all_shots = [s["id"] for s in self.storyboard.get("shots", [])]
        target_ids = shot_ids or all_shots

        summary: Dict[str, Any] = {
            "total_requested": len(target_ids),
            "success": [],
            "cached": [],
            "failed": [],
            "dry_run": [],
        }

        for s_id in target_ids:
            res = self.generate_shot(s_id, force=force, dry_run=dry_run)
            status = res.get("status")
            if status in summary:
                summary[status].append(res)
            else:
                summary["failed"].append(res)

        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Keyframe generation orchestrator (Cloudflare FLUX.2 klein 4B)")
    parser.add_argument("--shot", default=None, help="Generate single shot (e.g. 'scene_01' or 'shot_01')")
    parser.add_argument("--shots", nargs="+", default=None, help="Generate multiple specific shots")
    parser.add_argument("--dry-run", action="store_true", help="Display prompt and cache key without calling API")
    parser.add_argument("--force", action="store_true", help="Force regeneration ignoring cache")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Cloudflare model identifier (default: {DEFAULT_MODEL})")
    parser.add_argument("--storyboard", default=None, help="Path to storyboard.json")
    args = parser.parse_args()

    # Validate storyboard first
    sb_path = Path(args.storyboard) if args.storyboard else PROJECT_ROOT / "storyboard.json"
    is_valid, errors = validate_storyboard(
        storyboard_path=sb_path,
        log_to_runs=False,
    )
    if not is_valid:
        print(f"[ERROR] Storyboard validation failed: {errors}", file=sys.stderr)
        return 1

    orchestrator = KeyframeOrchestrator(
        storyboard_path=sb_path,
        model=args.model,
    )

    if args.shot:
        target_list = [args.shot]
    elif args.shots:
        target_list = args.shots
    else:
        # If no shot specified and not dry-run, warn user to avoid accidental full generation
        if not args.dry_run:
            print("[INFO] No specific shot requested. Specify --shot <id> or --dry-run.", file=sys.stderr)
            return 0
        target_list = [s["id"] for s in orchestrator.storyboard.get("shots", [])]

    results = orchestrator.generate_shots(
        shot_ids=target_list,
        force=args.force,
        dry_run=args.dry_run,
    )

    print("\n=== Keyframe Generation Summary ===")
    print(f"Total:   {results['total_requested']}")
    print(f"Success: {len(results['success'])}")
    print(f"Cached:  {len(results['cached'])}")
    print(f"Failed:  {len(results['failed'])}")
    print(f"Dry-run: {len(results['dry_run'])}")

    return 1 if results["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
