"""CLI interface for model-agnostic video generation and bundle management.

Module: pipeline/video/__main__.py

Provides:
- python -m pipeline.video generate --shot-id shot_01
- python -m pipeline.video generate --all
- python -m pipeline.video bundle --shot-id shot_01
- python -m pipeline.video bundle --all
- python -m pipeline.video import-outputs outputs/colab_output.zip
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.video.colab_bundle import export_colab_bundle, import_colab_outputs
from pipeline.video.svd_adapter import SVDXTAdapter
from pipeline.video.generator_base import ShotVideoInput, VideoGenerationParams

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("pipeline.video")


def handle_bundle(args: argparse.Namespace) -> None:
    shots_filter = None
    if not args.all:
        if not args.shot_id:
            logger.error("Please specify --shot-id <shot_id> or --all.")
            sys.exit(1)
        shots_filter = [args.shot_id]

    out_zip = export_colab_bundle(
        output_dir=PROJECT_ROOT / "outputs" / "colab_bundle",
        zip_output_path=PROJECT_ROOT / "outputs" / "colab_input.zip",
        shots_filter=shots_filter,
    )
    print(f"[OK] Colab input bundle created at: {out_zip}")


def handle_generate(args: argparse.Namespace) -> None:
    """Generate videos using local adapter (or mock/dry-run if no GPU)."""
    adapter = SVDXTAdapter()
    caps = adapter.get_capabilities()
    
    with open(PROJECT_ROOT / "storyboard.json", "r", encoding="utf-8") as f:
        sb = json.load(f)
        
    shots = sb.get("shots", [])
    if not args.all:
        if not args.shot_id:
            logger.error("Please specify --shot-id <shot_id> or --all.")
            sys.exit(1)
        shots = [s for s in shots if (s.get("shot_id") == args.shot_id or s.get("id") == args.shot_id)]
        if not shots:
            logger.error("Shot '%s' not found in storyboard.json.", args.shot_id)
            sys.exit(1)

    print("=" * 60)
    print(f"VIDEO GENERATION (Model: {caps.model_id})")
    print(f"Target Shots: {[s.get('shot_id') or s.get('id') for s in shots]}")
    print("=" * 60)

    # In local environment without GPU or with dry-run
    can_run, issues = adapter.validate_environment()
    if not can_run and not args.dry_run:
        print("[NOTICE] Local environment cannot run SVD-XT directly:")
        for issue in issues:
            print(f"  - {issue}")
        print("\nGoogle Colab GPU environment is recommended.")
        print("To package these shots for Colab execution, run:")
        if args.all:
            print("  python -m pipeline.video bundle --all")
        else:
            print(f"  python -m pipeline.video bundle --shot-id {args.shot_id}")
        return

    print("[INFO] Generation execution ready.")


def handle_import(args: argparse.Namespace) -> None:
    src_path = Path(args.path)
    if not src_path.exists():
        logger.error("Source archive or directory does not exist: %s", src_path)
        sys.exit(1)
        
    results = import_colab_outputs(
        archive_or_dir=src_path,
        videos_dest_dir=PROJECT_ROOT / "assets" / "video",
        storyboard_path=PROJECT_ROOT / "storyboard.json",
        force=args.force,
    )
    print("\nImport Summary:")
    print(f"  - Imported: {len(results.get('imported', []))} shots")
    print(f"  - Cached:   {len(results.get('cached', []))} shots")
    print(f"  - Failed:   {len(results.get('failed', []))} shots")
    if results.get("failed"):
        for f in results["failed"]:
            print(f"    [FAIL] {f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Model-Agnostic Video Generation CLI.")
    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # bundle
    sub_bundle = subparsers.add_parser("bundle", help="Package keyframes and manifest into colab_input.zip")
    sub_bundle.add_argument("--shot-id", type=str, help="Single shot ID (e.g. shot_01)")
    sub_bundle.add_argument("--all", action="store_true", help="Package all shots")

    # generate
    sub_gen = subparsers.add_parser("generate", help="Generate video clip(s)")
    sub_gen.add_argument("--shot-id", type=str, help="Single shot ID (e.g. shot_01)")
    sub_gen.add_argument("--all", action="store_true", help="Generate all shots")
    sub_gen.add_argument("--dry-run", action="store_true", help="Perform dry-run inspection")
    sub_gen.add_argument("--force", action="store_true", help="Force regeneration bypassing cache")

    # import-outputs
    sub_import = subparsers.add_parser("import-outputs", help="Import colab_output.zip into assets/video/")
    sub_import.add_argument("path", type=str, help="Path to colab_output.zip or folder")
    sub_import.add_argument("--force", action="store_true", help="Overwrite existing assets")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(0)

    if args.command == "bundle":
        handle_bundle(args)
    elif args.command == "generate":
        handle_generate(args)
    elif args.command == "import-outputs":
        handle_import(args)


if __name__ == "__main__":
    main()
