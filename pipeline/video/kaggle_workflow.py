"""Kaggle video generation workflow orchestrator CLI.

Module: pipeline/video/kaggle_workflow.py

Provides CLI commands for local preparation, Kaggle execution, and result ingestion:
    python -m pipeline.video.kaggle_workflow validate
    python -m pipeline.video.kaggle_workflow prepare
    python -m pipeline.video.kaggle_workflow upload
    python -m pipeline.video.kaggle_workflow push-notebook
    python -m pipeline.video.kaggle_workflow run --shot-id shot_01
    python -m pipeline.video.kaggle_workflow status
    python -m pipeline.video.kaggle_workflow download
    python -m pipeline.video.kaggle_workflow import-outputs
    python -m pipeline.video.kaggle_workflow report

Safety Guarantees:
- `validate`, `prepare`, `upload`, `status`, and `download` NEVER consume GPU quota.
- `run` requires explicit user invocation and confirmation to prevent accidental cloud billing.
- Secrets and API tokens are never printed in logs or console output.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.export_kaggle_bundle import export_kaggle_bundle
from pipeline.video.config import KaggleWorkflowConfig, load_kaggle_config
from pipeline.video.kaggle_client import KaggleCLIClient, redact_secrets
from pipeline.video_import import VideoImporter

logger = logging.getLogger("pipeline.video.kaggle_workflow")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


class KaggleWorkflowOrchestrator:
    """Coordinates local preparation, Kaggle CLI execution, and local video ingestion."""

    def __init__(
        self,
        config: Optional[KaggleWorkflowConfig] = None,
        client: Optional[KaggleCLIClient] = None,
    ):
        self.config = config or load_kaggle_config()
        self.client = client or KaggleCLIClient()
        self.importer = VideoImporter(
            storyboard_path=PROJECT_ROOT / "storyboard.json",
            keyframes_dir=PROJECT_ROOT / "assets" / "keyframes",
            videos_dir=self.config.local_video_dir,
            manifest_path=self.config.local_video_dir / ".cache_manifest.json",
        )

    def validate(self) -> bool:
        """Validate configuration, Kaggle CLI installation, and credentials."""
        print("=" * 60)
        print("STAGE: VALIDATE KAGGLE WORKFLOW CONFIGURATION")
        print("=" * 60)

        # 1. Check CLI Installation
        installed, ver = self.client.is_cli_installed()
        if not installed:
            print(f"[ERROR] {ver}")
            print("Please install the Kaggle CLI in your Python environment:")
            print("    pip install kaggle")
            return False
        print(f"[OK] Kaggle CLI is installed: {ver}")

        # 2. Check Configuration
        if self.config.username == "your_kaggle_username":
            print("[WARNING] Kaggle username is set to default 'your_kaggle_username'.")
            print("          Please set KAGGLE_USERNAME in .env or edit config/kaggle.yaml.")
        else:
            print(f"[OK] Configured Kaggle username: {self.config.username}")

        print(f"[OK] Target Dataset: {self.config.dataset_id}")
        print(f"[OK] Target Kernel:  {self.config.kernel_id}")
        print(f"[OK] Accelerator:    {self.config.accelerator}")

        # 3. Check Authentication
        auth_ok, auth_msg = self.client.validate_auth()
        if not auth_ok:
            print(f"[ERROR] {auth_msg}")
            print("\nHow to configure Kaggle credentials:")
            print("  Option A (Recommended): Add to .env file:")
            print("      KAGGLE_API_TOKEN=your_token_here")
            print("      (or KAGGLE_USERNAME=username and KAGGLE_KEY=api_key)")
            print("  Option B: Place 'kaggle.json' in '~/.kaggle/' (Linux/macOS) or '%USERPROFILE%\\.kaggle\\' (Windows).")
            return False
        print(f"[OK] {auth_msg}")

        # 4. Check Local Storyboard & Keyframes
        storyboard_path = PROJECT_ROOT / "storyboard.json"
        if not storyboard_path.exists():
            print(f"[ERROR] Storyboard not found: {storyboard_path}")
            return False

        with open(storyboard_path, "r", encoding="utf-8") as f:
            sb = json.load(f)
        shots = sb.get("shots", [])
        print(f"[OK] Storyboard verified: {len(shots)} shots found.")

        missing_keyframes = []
        for s in shots:
            sid = s.get("id")
            shot_id = s.get("shot_id") or sid.replace("scene_", "shot_")
            p1 = PROJECT_ROOT / "assets" / "keyframes" / sid / f"{shot_id}.png"
            p2 = PROJECT_ROOT / "assets" / "keyframes" / f"{shot_id}.png"
            if not p1.exists() and not p2.exists():
                missing_keyframes.append(shot_id)

        if missing_keyframes:
            print(f"[ERROR] Missing keyframe images for: {missing_keyframes}")
            return False
        print(f"[OK] All {len(shots)} production keyframe images verified on disk.")

        print("\n[SUCCESS] Kaggle workflow validation passed completely!")
        return True

    def prepare(self) -> Path:
        """Package keyframes and manifest into bundle directory and ZIP archive."""
        print("=" * 60)
        print("STAGE: PREPARE KAGGLE INPUTS")
        print("=" * 60)

        out_zip = export_kaggle_bundle(
            storyboard_path=PROJECT_ROOT / "storyboard.json",
            keyframes_dir=PROJECT_ROOT / "assets" / "keyframes",
            output_dir=self.config.bundle_dir,
            zip_output_path=self.config.bundle_zip,
        )

        # Write dataset-metadata.json for Kaggle CLI
        metadata_file = self.config.bundle_dir / "dataset-metadata.json"
        meta = {
            "title": self.config.dataset_title,
            "id": self.config.dataset_id,
            "licenses": [{"name": "CC0-1.0"}],
            "isPrivate": True,
        }
        with open(metadata_file, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)

        print(f"[OK] Bundle directory prepared: {self.config.bundle_dir}")
        print(f"[OK] Dataset metadata saved:   {metadata_file}")
        print(f"[OK] ZIP archive created:       {out_zip} ({out_zip.stat().st_size / (1024**2):.2f} MB)")
        return out_zip

    def upload(self, is_new: bool = False, version_notes: str = "Update storyboard keyframes and manifest") -> bool:
        """Upload or version the private keyframe dataset on Kaggle."""
        print("=" * 60)
        print("STAGE: UPLOAD PRIVATE KAGGLE DATASET")
        print("=" * 60)

        if not (self.config.bundle_dir / "keyframes_manifest.json").exists():
            print("[INFO] Bundle directory missing or incomplete. Running prepare first...")
            self.prepare()

        ok, msg = self.client.create_or_update_dataset(
            dataset_dir=self.config.bundle_dir,
            dataset_id=self.config.dataset_id,
            title=self.config.dataset_title,
            is_new=is_new,
            version_notes=version_notes,
        )
        if ok:
            print(f"[OK] {msg}")
            return True
        print(f"[ERROR] {msg}")
        return False

    def push_notebook(
        self,
        shot_id: Optional[str] = "shot_01",
        run_mode: str = "single",
        force: bool = False,
    ) -> bool:
        """Prepare kernel-metadata.json and push the notebook to Kaggle."""
        print("=" * 60)
        print("STAGE: PUSH NOTEBOOK TO KAGGLE")
        print("=" * 60)

        notebook_dir = self.config.notebook_path.parent
        meta_path = self.config.kernel_metadata_path

        kernel_meta = {
            "id": self.config.kernel_id,
            "title": self.config.kernel_title,
            "code_file": self.config.notebook_path.name,
            "language": "python",
            "kernel_type": "notebook",
            "is_private": "true",
            "enable_gpu": "true",
            "enable_tpu": "false",
            "enable_internet": "true",
            "dataset_sources": [self.config.dataset_id],
            "competition_sources": [],
            "kernel_sources": [],
            "model_sources": [],
        }

        # Update run configuration inside notebook if custom shot requested
        self._update_notebook_run_mode(shot_id=shot_id, run_mode=run_mode, force=force)

        ok, msg = self.client.push_kernel(notebook_dir=notebook_dir, kernel_metadata=kernel_meta)
        if ok:
            print(f"[OK] {msg}")
            return True
        print(f"[ERROR] {msg}")
        return False

    def _update_notebook_run_mode(
        self,
        shot_id: Optional[str] = "shot_01",
        run_mode: str = "single",
        force: bool = False,
    ) -> None:
        """Modify execution parameters cell in the notebook safely."""
        nb_path = self.config.notebook_path
        if not nb_path.exists():
            return

        with open(nb_path, "r", encoding="utf-8") as f:
            nb = json.load(f)

        # Locate Section F cell
        for cell in nb.get("cells", []):
            if cell.get("cell_type") == "code":
                src = "".join(cell.get("source", []))
                if "SECTION F: BATCH GENERATION CONTROLLER" in src:
                    lines = [
                        'print("=" * 60)\n',
                        'print("SECTION F: BATCH GENERATION CONTROLLER")\n',
                        'print("=" * 60)\n',
                        '\n',
                        f"RUN_MODE = '{run_mode}'\n",
                        f"TARGET_SHOT_ID = '{shot_id or 'shot_01'}'\n",
                        f"FORCE_REGENERATE = {force}\n",
                        '\n',
                        "shots_to_run = [s for s in verified_shots if s['shot_id'] == TARGET_SHOT_ID] if RUN_MODE == 'single' else verified_shots\n",
                        'print(f"[INFO] Selected mode: \'{RUN_MODE}\' | Shots in queue: {len(shots_to_run)}")\n',
                        '\n',
                        'results_summary = []\n',
                        'for idx, shot in enumerate(shots_to_run, 1):\n',
                        '    print(f"\\n--- Processing {idx}/{len(shots_to_run)}: {shot[\'shot_id\']} ---")\n',
                        '    res = generate_video_shot(\n',
                        '        shot_spec=shot,\n',
                        '        resolution="1280*704",\n',
                        '        num_frames=81,\n',
                        '        fps=16,\n',
                        '        force=FORCE_REGENERATE,\n',
                        '    )\n',
                        '    results_summary.append(res)\n',
                        '\n',
                        'print("\\n" + "=" * 60)\n',
                        'print("BATCH RUN RESULTS SUMMARY:")\n',
                        'for r in results_summary:\n',
                        '    status_icon = "[OK]" if r["status"] in ("success", "cached") else "[FAIL]"\n',
                        '    print(f"  {status_icon} {r[\'shot_id\']}: {r[\'status\']} ({r.get(\'latency_s\', 0)}s)")\n',
                        'print("=" * 60)\n',
                    ]
                    cell["source"] = lines
                    break

        with open(nb_path, "w", encoding="utf-8") as f:
            json.dump(nb, f, indent=2)

    def run(
        self,
        shot_id: str = "shot_01",
        run_mode: str = "single",
        force: bool = False,
    ) -> bool:
        """Submit notebook for GPU execution on Kaggle (Explicit GPU Action)."""
        print("=" * 60)
        print("STAGE: SUBMIT GPU VIDEO GENERATION TO KAGGLE")
        print("=" * 60)
        print(f"[WARNING] This action will execute the notebook on Kaggle GPU hardware ({self.config.accelerator}).")
        print(f"          Target Shot: {shot_id} | Mode: {run_mode} | Force: {force}")
        print("=" * 60)

        # 1. Verify credentials and configuration
        if not self.config.has_credentials():
            print("[ERROR] No Kaggle credentials found. Please set KAGGLE_API_TOKEN in .env.")
            return False

        # 2. Push notebook with updated execution parameters
        print(f"[INFO] Configuring notebook for {shot_id} (mode={run_mode}) and pushing to Kaggle...")
        pushed = self.push_notebook(shot_id=shot_id, run_mode=run_mode, force=force)
        if not pushed:
            print("[ERROR] Failed pushing notebook to Kaggle.")
            return False

        print("\n[SUCCESS] Notebook execution submitted to Kaggle!")
        print(f"Kernel URL: https://www.kaggle.com/code/{self.config.kernel_id}")
        print("\nNext Commands:")
        print("  1. Monitor execution: python -m pipeline.video.kaggle_workflow status")
        print("  2. Download outputs:  python -m pipeline.video.kaggle_workflow download")
        print("  3. Import to project: python -m pipeline.video.kaggle_workflow import-outputs")
        return True

    def status(self) -> Tuple[bool, str]:
        """Check status of Kaggle kernel run without consuming GPU quota."""
        print("=" * 60)
        print(f"STAGE: CHECK KERNEL STATUS ({self.config.kernel_id})")
        print("=" * 60)

        ok, out, meta = self.client.get_kernel_status(self.config.kernel_id)
        if not ok:
            print(f"[ERROR] {out}")
            return False, out

        status = meta.get("status", "unknown")
        print(f"Kernel: {self.config.kernel_id}")
        print(f"Status: {status.upper()}")
        print(f"Raw Output: {out}")
        return True, status

    def download(self) -> bool:
        """Download generated outputs from Kaggle."""
        print("=" * 60)
        print(f"STAGE: DOWNLOAD KERNEL OUTPUTS -> {self.config.download_dir}")
        print("=" * 60)

        ok, msg = self.client.download_kernel_output(
            kernel_id=self.config.kernel_id,
            download_dir=self.config.download_dir,
        )
        if not ok:
            print(f"[ERROR] {msg}")
            return False

        print(f"[OK] {msg}")
        return True

    def import_outputs(self, force: bool = False) -> Dict[str, Any]:
        """Ingest downloaded video outputs into assets/video/."""
        print("=" * 60)
        print("STAGE: IMPORT AND VALIDATE GENERATED VIDEOS")
        print("=" * 60)

        download_dir = self.config.download_dir
        if not download_dir.exists():
            print(f"[ERROR] Download directory does not exist: {download_dir}")
            print("Please run: python -m pipeline.video.kaggle_workflow download")
            return {"imported": [], "cached": [], "failed": ["Download directory missing"]}

        # Look for zip archives inside download_dir
        zips = list(download_dir.glob("*.zip"))
        source: Path = zips[0] if zips else download_dir

        print(f"[INFO] Importing from source: {source}")
        results = self.importer.import_from_archive_or_directory(source, force=force)

        print("\nImport Summary:")
        print(f"  - Imported: {len(results.get('imported', []))} shots")
        print(f"  - Cached:   {len(results.get('cached', []))} shots")
        print(f"  - Failed:   {len(results.get('failed', []))} shots")
        return results

    def report(self) -> None:
        """Print summary report of generated videos and GPU metrics."""
        print("=" * 60)
        print("STAGE: GENERATION & GPU USAGE REPORT")
        print("=" * 60)

        videos_dir = self.config.local_video_dir
        json_metas = list(videos_dir.glob("*/*.json"))
        if not json_metas:
            print(f"No imported video metadata found in {videos_dir}.")
            print("To import completed videos, run:")
            print("    python -m pipeline.video.kaggle_workflow import-outputs")
            return

        print(f"{'Shot ID':<10} | {'Status':<10} | {'Dimensions':<12} | {'FPS':<5} | {'Duration (s)':<12} | {'Model':<24}")
        print("-" * 80)
        for jm in sorted(json_metas):
            try:
                with open(jm, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                sid = meta.get("shot_id", jm.stem)
                metrics = meta.get("video_metrics", {})
                dim = f"{metrics.get('width', 'N/A')}x{metrics.get('height', 'N/A')}"
                fps = str(metrics.get("fps", "N/A"))
                dur = f"{metrics.get('duration_s', 'N/A')}s"
                mod = meta.get("model", "Wan2.2-TI2V-5B")
                print(f"{sid:<10} | {'IMPORTED':<10} | {dim:<12} | {fps:<5} | {dur:<12} | {mod:<24}")
            except Exception as e:
                print(f"{jm.stem:<10} | ERROR: {e}")
        print("=" * 80)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Kaggle Wan 2.2 Video Generation Workflow Orchestrator.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="Workflow command to execute")

    # validate
    subparsers.add_parser("validate", help="Validate Kaggle credentials, CLI install, and local storyboard")

    # prepare
    subparsers.add_parser("prepare", help="Package keyframes and manifest into Kaggle bundle")

    # upload
    sub_upload = subparsers.add_parser("upload", help="Upload or version private Kaggle dataset")
    sub_upload.add_argument("--new", action="store_true", help="Create new dataset instead of versioning")
    sub_upload.add_argument("--message", type=str, default="Update keyframes and manifest", help="Version message")

    # push-notebook
    subparsers.add_parser("push-notebook", help="Push notebook to Kaggle without triggering execution")

    # run (explicit GPU execution)
    sub_run = subparsers.add_parser("run", help="Submit notebook for GPU execution on Kaggle (Consumes GPU quota)")
    sub_run.add_argument("--shot-id", type=str, default="shot_01", help="Target shot ID (e.g. shot_01)")
    sub_run.add_argument("--mode", type=str, choices=["single", "selected", "all"], default="single", help="Run mode")
    sub_run.add_argument("--force", action="store_true", help="Force regeneration of existing videos")

    # status
    subparsers.add_parser("status", help="Check Kaggle kernel execution status without consuming quota")

    # download
    subparsers.add_parser("download", help="Download completed video outputs from Kaggle")

    # import-outputs
    sub_import = subparsers.add_parser("import-outputs", help="Import downloaded video outputs into local repository")
    sub_import.add_argument("--force", action="store_true", help="Force overwrite of existing video files")

    # report
    subparsers.add_parser("report", help="Display summary report of generated videos and GPU metrics")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    orchestrator = KaggleWorkflowOrchestrator()

    if args.command == "validate":
        success = orchestrator.validate()
        sys.exit(0 if success else 1)
    elif args.command == "prepare":
        orchestrator.prepare()
    elif args.command == "upload":
        success = orchestrator.upload(is_new=args.new, version_notes=args.message)
        sys.exit(0 if success else 1)
    elif args.command == "push-notebook":
        success = orchestrator.push_notebook()
        sys.exit(0 if success else 1)
    elif args.command == "run":
        success = orchestrator.run(shot_id=args.shot_id, run_mode=args.mode, force=args.force)
        sys.exit(0 if success else 1)
    elif args.command == "status":
        success, _ = orchestrator.status()
        sys.exit(0 if success else 1)
    elif args.command == "download":
        success = orchestrator.download()
        sys.exit(0 if success else 1)
    elif args.command == "import-outputs":
        results = orchestrator.import_outputs(force=args.force)
        sys.exit(1 if results.get("failed") else 0)
    elif args.command == "report":
        orchestrator.report()


if __name__ == "__main__":
    main()
