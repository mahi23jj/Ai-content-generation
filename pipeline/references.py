"""Character & Visual-Style Reference Generation Runner for The Two Medicines.

Module: pipeline/references.py
Model: @cf/black-forest-labs/flux-2-klein-4b
Config: config/character_candidates.json

Prepares and executes the generation of four character reference-sheet candidates
using Cloudflare Workers AI and FLUX.2 klein 4B.

Guarantees:
- Reads credentials (CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN) from .env / environment.
- Never prints or exposes secrets.
- Supports dry-run mode (--dry-run) to preview prompts, seeds, and output paths without calling API.
- Validates image decodability and writes companion metadata.
- Records all generation attempts in runs.jsonl via log_call().
- Never overwrites or auto-selects a golden reference without explicit human choice.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent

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
from pipeline.keyframes_orchestrator import compute_cache_key, validate_image_file

logger = logging.getLogger("pipeline.references")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

DEFAULT_CANDIDATES_CONFIG = PROJECT_ROOT / "config" / "character_candidates.json"


def load_candidate_configurations(config_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load and validate the 4 candidate configurations."""
    target_path = config_path or DEFAULT_CANDIDATES_CONFIG
    if not target_path.exists():
        raise FileNotFoundError(f"Candidate configuration file not found at: {target_path}")

    with open(target_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    candidates = data.get("candidates", [])
    if len(candidates) != 4:
        raise ValueError(f"Expected exactly 4 candidate configurations, found {len(candidates)}.")

    return data


class ReferenceCandidateRunner:
    """Manages dry-run inspection and generation of character reference candidates."""

    def __init__(
        self,
        config_path: Optional[Path] = None,
        client: Optional[CloudflareFluxClient] = None,
    ):
        self.config_path = config_path or DEFAULT_CANDIDATES_CONFIG
        self.config_data = load_candidate_configurations(self.config_path)
        self.candidates: List[Dict[str, Any]] = self.config_data.get("candidates", [])
        self.model = self.config_data.get("model", DEFAULT_MODEL)
        self.client = client

    def preview_candidates(self) -> List[Dict[str, Any]]:
        """Return dry-run specifications for all 4 candidates without calling the API."""
        preview_list = []
        for cand in self.candidates:
            c_id = cand["id"]
            prompt = cand["prompt"]
            seed = cand["seed"]
            params = cand.get("parameters", {})
            out_rel = cand["output_path"]
            out_abs = PROJECT_ROOT / out_rel
            cache_key = compute_cache_key(prompt=prompt, seed=seed, model=self.model, params=params)

            preview_list.append({
                "candidate_id": c_id,
                "name": cand.get("name"),
                "seed": seed,
                "model": self.model,
                "difference": cand.get("difference_description"),
                "parameters": params,
                "output_path": str(out_abs),
                "cache_key": cache_key,
                "prompt": prompt,
            })
        return preview_list

    def generate_candidate(
        self,
        candidate_id: str,
        force: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Generate a single candidate reference image."""
        target = next((c for c in self.candidates if c["id"] == candidate_id), None)
        if not target:
            raise ValueError(f"Candidate '{candidate_id}' not found in configuration.")

        c_id = target["id"]
        c_name = target.get("name", c_id)
        prompt = target["prompt"]
        seed = target["seed"]
        params = target.get("parameters", {})
        out_path = PROJECT_ROOT / target["output_path"]
        meta_path = PROJECT_ROOT / target["meta_path"]

        cache_key = compute_cache_key(prompt=prompt, seed=seed, model=self.model, params=params)

        if dry_run:
            logger.info("[DRY-RUN] Candidate: %s (%s)", c_id, c_name)
            logger.info("  Model:       %s", self.model)
            logger.info("  Seed:        %d", seed)
            logger.info("  Cache Key:   %s", cache_key)
            logger.info("  Output Path: %s", out_path)
            logger.info("  Variation:   %s", target.get("difference_description"))
            return {
                "status": "dry_run",
                "candidate_id": c_id,
                "name": c_name,
                "cache_key": cache_key,
                "output_path": str(out_path),
            }

        # Check existing cached image
        if not force and out_path.exists():
            is_valid, size, fmt = validate_image_file(out_path)
            if is_valid and meta_path.exists():
                try:
                    with open(meta_path, "r", encoding="utf-8") as fm:
                        stored_meta = json.load(fm)
                    if stored_meta.get("cache_key") == cache_key:
                        logger.info("[CACHE HIT] %s matches cache key %s. Skipping API call.", c_id, cache_key[:8])
                        log_call(
                            stage="reference_candidate",
                            model=self.model,
                            params={"candidate_id": c_id, "cache_key": cache_key, "dimensions": size},
                            seed=seed,
                            latency_s=0.0,
                            cost_usd=0.0,
                            status="cached",
                        )
                        return {
                            "status": "cached",
                            "candidate_id": c_id,
                            "name": c_name,
                            "output_path": str(out_path),
                            "dimensions": size,
                            "cache_key": cache_key,
                        }
                except Exception:
                    pass

        # Call Cloudflare client
        logger.info("[GENERATING] Candidate %s (%s) using %s (seed=%d)...", c_id, c_name, self.model, seed)
        client = self.client or CloudflareFluxClient(model=self.model)

        start_time = time.perf_counter()
        try:
            image_bytes, client_meta = client.generate_image(
                prompt=prompt,
                seed=seed,
                num_steps=params.get("num_steps"),
                guidance=params.get("guidance"),
                width=params.get("width"),
                height=params.get("height"),
            )
            latency = time.perf_counter() - start_time

            # Write output image
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(image_bytes)

            # Validate saved file
            is_valid, size, fmt = validate_image_file(out_path)
            if not is_valid:
                raise CloudflareAPIError(f"Saved candidate image validation failed: {fmt}")

            # Write companion metadata
            metadata_record = {
                "candidate_id": c_id,
                "name": c_name,
                "model": self.model,
                "seed": seed,
                "cache_key": cache_key,
                "parameters": params,
                "difference": target.get("difference_description"),
                "prompt": prompt,
                "latency_s": round(latency, 3),
                "dimensions": size,
                "format": fmt,
                "file_size_bytes": len(image_bytes),
                "timestamp": time.time(),
            }
            with open(meta_path, "w", encoding="utf-8") as f_meta:
                json.dump(metadata_record, f_meta, indent=2)

            log_call(
                stage="reference_candidate",
                model=self.model,
                params={
                    "candidate_id": c_id,
                    "cache_key": cache_key,
                    "dimensions": size,
                    "output_path": str(out_path),
                },
                seed=seed,
                latency_s=latency,
                cost_usd=None,
                status="success",
            )

            logger.info("[SUCCESS] Generated %s (%s, %dx%d, latency: %.2fs)", c_id, fmt, size[0], size[1], latency)
            return {
                "status": "success",
                "candidate_id": c_id,
                "name": c_name,
                "output_path": str(out_path),
                "dimensions": size,
                "latency_s": round(latency, 3),
                "cache_key": cache_key,
            }

        except Exception as e:
            latency = time.perf_counter() - start_time
            err_msg = str(e)
            logger.error("[ERROR] Generation failed for candidate %s: %s", c_id, err_msg)
            log_call(
                stage="reference_candidate",
                model=self.model,
                params={"candidate_id": c_id, "cache_key": cache_key},
                seed=seed,
                latency_s=latency,
                cost_usd=0.0,
                status="failed",
                error=err_msg,
            )
            return {
                "status": "failed",
                "candidate_id": c_id,
                "name": c_name,
                "error": err_msg,
            }

    def generate_all_candidates(
        self,
        force: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Process all four candidates sequentially."""
        results: Dict[str, Any] = {
            "total": len(self.candidates),
            "success": [],
            "cached": [],
            "failed": [],
            "dry_run": [],
        }

        for cand in self.candidates:
            res = self.generate_candidate(cand["id"], force=force, dry_run=dry_run)
            status = res.get("status")
            if status in results:
                results[status].append(res)
            else:
                results["failed"].append(res)

        return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate 4 Character Reference Candidates (Cloudflare FLUX.2 klein 4B)")
    parser.add_argument("--dry-run", action="store_true", help="Display candidate prompts and settings without calling API")
    parser.add_argument("--candidate", default=None, choices=["candidate_01", "candidate_02", "candidate_03", "candidate_04"], help="Generate specific candidate only")
    parser.add_argument("--force", action="store_true", help="Force regeneration ignoring cache")
    parser.add_argument("--config", default=None, help="Path to character_candidates.json")
    args = parser.parse_args()

    cfg_path = Path(args.config) if args.config else DEFAULT_CANDIDATES_CONFIG
    runner = ReferenceCandidateRunner(config_path=cfg_path)

    if args.candidate:
        res = runner.generate_candidate(args.candidate, force=args.force, dry_run=args.dry_run)
        print(json.dumps(res, indent=2))
        return 1 if res.get("status") == "failed" else 0

    results = runner.generate_all_candidates(force=args.force, dry_run=args.dry_run)

    print("\n=== Character Reference Candidates Summary ===")
    print(f"Total Candidates: {results['total']}")
    print(f"Success:          {len(results['success'])}")
    print(f"Cached:           {len(results['cached'])}")
    print(f"Failed:           {len(results['failed'])}")
    print(f"Dry-run:          {len(results['dry_run'])}")

    if results["dry_run"]:
        print("\nCandidate Outputs (Preview):")
        for item in results["dry_run"]:
            print(f"  [{item['candidate_id']}] -> {item['output_path']}")

    if results["success"]:
        print("\nGenerated Candidates Ready For Human Review:")
        for item in results["success"]:
            print(f"  [{item['candidate_id']}] {item['name']} -> {item['output_path']} ({item['dimensions'][0]}x{item['dimensions'][1]})")

    return 1 if results["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
