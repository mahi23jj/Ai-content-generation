"""CLI Entry Point for ACE-Step 1.5 Music Generation Pipeline.

Provides commands to prepare, submit, monitor, download, validate,
and select musical soundtrack candidates for The Two Medicines.
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from pipeline.music.cache import compute_music_cache_key
from pipeline.music.config import load_music_config
from pipeline.music.import_results import import_music_results
from pipeline.music.kaggle_client import KaggleMusicClient
from pipeline.music.manifest import create_music_manifest, save_music_manifest
from pipeline.music.prompt_builder import build_candidate_prompts
from pipeline.music.select_candidate import list_candidates, select_music_candidate

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("pipeline.music")


def cmd_config_check(args):
    """Verify configuration, Kaggle credentials, and environment status."""
    print("=" * 60)
    print("MUSIC GENERATION CONFIGURATION & CREDENTIALS CHECK")
    print("=" * 60)
    cfg = load_music_config()
    client = KaggleMusicClient(config=cfg)
    creds_ok = client.check_credentials()

    print(f"Project:            {cfg.project_name}")
    print(f"Model ID:           {cfg.model_id}")
    print(f"Target Duration:    {cfg.target_duration_s} seconds")
    print(f"Candidates Count:   {len(cfg.candidates)}")
    print(f"Kaggle Kernel ID:   {cfg.kaggle.kernel_id}")
    print(f"Kaggle Accelerator: {cfg.kaggle.accelerator}")
    print(f"Internet Enabled:   {cfg.kaggle.internet_enabled}")
    print(f"Credentials Status: {'[OK] Configured' if creds_ok else '[WARN] Missing or Incomplete'}")
    print(f"Assets Directory:   {cfg.music_dir}")
    print("=" * 60)
    return 0 if creds_ok else 1


def cmd_kaggle_pull(args):
    """Pull remote Kaggle notebook for inspection."""
    print("Pulling Kaggle notebook...")
    cfg = load_music_config()
    client = KaggleMusicClient(config=cfg)
    dest = Path(args.dest) if args.dest else cfg.music_dir / "kaggle" / "remote"
    res = client.pull_notebook(dest_dir=dest)
    if res.get("status") == "success":
        print(f"[SUCCESS] Pulled remote kernel to {res.get('dest_dir')}")
        return 0
    else:
        print(f"[ERROR] Failed to pull kernel: {res.get('error')}")
        return 1


def cmd_prepare(args):
    """Prepare prompts, manifest, and cache keys for execution."""
    print("=" * 60)
    print("PREPARING MUSIC GENERATION RUN")
    print("=" * 60)
    cfg = load_music_config()
    prompts = build_candidate_prompts(cfg.prompt_file)
    print(f"[OK] Formatted {len(prompts)} candidate prompts.")

    for p in prompts:
        ckey = compute_music_cache_key(
            base_prompt=p["base_prompt"],
            candidate_prompt=p["full_prompt"],
            seed=p["seed"],
            model_name=cfg.model_name,
            model_version=cfg.model_version,
            duration_s=cfg.target_duration_seconds,
            params={
                "guidance_scale": cfg.guidance_scale,
                "num_inference_steps": cfg.num_inference_steps,
            },
        )
        print(f"  - {p['candidate_id']}: Seed={p['seed']}, CacheKey={ckey[:12]}...")

    manifest = create_music_manifest(config=cfg)
    manifest_path = save_music_manifest(manifest, config=cfg)
    print(f"[SUCCESS] Job manifest created at: {manifest_path}")
    return 0


def cmd_show_manifest(args):
    """Display the generated manifest."""
    cfg = load_music_config()
    m_path = cfg.manifest_path
    if not m_path.exists():
        print(f"[ERROR] Manifest not found at {m_path}. Run 'python -m pipeline.music prepare' first.")
        return 1
    with open(m_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0


def cmd_submit(args):
    """Submit music generation notebook to Kaggle."""
    if not args.force:
        print("[WARNING] Submitting to Kaggle will consume GPU quota.")
        print("          Use --force to proceed.")
        return 1

    cfg = load_music_config()
    client = KaggleMusicClient(config=cfg)
    print("Pushing notebook to Kaggle...")
    res = client.push_notebook()
    if res.get("status") == "success":
        print("[SUCCESS] Notebook pushed to Kaggle!")
        print(f"Kernel URL: {res.get('url')}")
        return 0
    else:
        print(f"[ERROR] Notebook push failed: {res.get('error')}")
        return 1


def cmd_status(args):
    """Check status of Kaggle kernel."""
    cfg = load_music_config()
    client = KaggleMusicClient(config=cfg)
    res = client.get_status()
    print(f"Kernel: {cfg.kaggle.kernel_id}")
    print(f"Status: {res.get('status')}")
    if res.get("raw_output"):
        print(f"Details: {res['raw_output']}")
    return 0


def cmd_logs(args):
    """Fetch logs from Kaggle kernel."""
    cfg = load_music_config()
    client = KaggleMusicClient(config=cfg)
    res = client.get_logs()
    print(f"--- Kernel Logs ({cfg.kaggle.kernel_id}) ---")
    print(res.get("logs", "No logs returned."))
    return 0


def cmd_download(args):
    """Download results from Kaggle."""
    cfg = load_music_config()
    client = KaggleMusicClient(config=cfg)
    dest = Path(args.dest) if args.dest else cfg.downloads_dir
    print(f"Downloading output to {dest}...")
    res = client.download_output(dest_dir=dest)
    if res.get("status") == "success":
        print(f"[SUCCESS] Download completed to {res.get('dest_dir')}")
        return 0
    else:
        print(f"[ERROR] Download failed: {res.get('error')}")
        return 1


def cmd_import(args):
    """Import and validate candidate files from downloaded archive."""
    print("=" * 60)
    print("IMPORTING & VALIDATING MUSIC RESULTS")
    print("=" * 60)
    cfg = load_music_config()
    try:
        res = import_music_results(
            archive_path=args.archive,
            config=cfg,
        )
        print(f"Status: {res['status']}")
        print(f"Imported candidates: {len(res['imported'])}")
        for c in res["imported"]:
            val_str = "[OK] Valid" if c["is_valid"] else f"[FAIL] Errors: {c['errors']}"
            print(f"  - {c['candidate_id']}: {c['duration_s']}s, {c['sample_rate']}Hz, SHA={c['sha256'][:10]}... {val_str}")
        return 0
    except Exception as e:
        print(f"[ERROR] Import failed: {e}")
        return 1


def cmd_compare(args):
    """Compare candidate music files."""
    print("=" * 70)
    print("CANDIDATE SOUNDTRACK COMPARISON TABLE")
    print("=" * 70)
    candidates = list_candidates()
    if not candidates:
        print("[INFO] No candidates imported yet. Run 'import-results' after download.")
        return 0

    print(f"{'Candidate':<15} | {'Duration (s)':<12} | {'Sample Rate':<11} | {'Valid':<7} | {'SHA-256 (prefix)':<16}")
    print("-" * 70)
    for c in candidates:
        v_str = "YES" if c["is_valid"] else "NO"
        print(f"{c['candidate_id']:<15} | {c['duration_s']:<12.2f} | {c['sample_rate']:<11} | {v_str:<7} | {c['sha256'][:16]:<16}")
    print("=" * 70)
    return 0


def cmd_select(args):
    """Select candidate for film assembly."""
    print("=" * 60)
    print(f"SELECTING OFFICIAL SOUNDTRACK: {args.candidate_id}")
    print("=" * 60)
    try:
        res = select_music_candidate(
            candidate_id=args.candidate_id,
            reason=args.reason or "Curated director selection for emotional narrative fit",
            approved_by=args.approved_by or "human_director",
        )
        print(f"[SUCCESS] Candidate {res['selected_candidate']} selected as official soundtrack.")
        print(f"Target file: {res['target_file']}")
        print(f"Duration:    {res['duration_s']:.2f} seconds")
        print(f"Sample Rate: {res['sample_rate']} Hz")
        print(f"SHA-256:     {res['sha256']}")
        print(f"Approved By: {res['approved_by']}")
        return 0
    except Exception as e:
        print(f"[ERROR] Selection failed: {e}")
        return 1


def main():
    parser = argparse.ArgumentParser(
        prog="pipeline.music",
        description="ACE-Step 1.5 Music Generation Orchestrator for The Two Medicines",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # config-check
    p_chk = subparsers.add_parser("config-check", help="Verify configuration and credentials")
    p_chk.set_defaults(func=cmd_config_check)

    # kaggle-pull
    p_pull = subparsers.add_parser("kaggle-pull", help="Pull remote Kaggle notebook")
    p_pull.add_argument("--dest", type=str, help="Destination directory")
    p_pull.set_defaults(func=cmd_kaggle_pull)

    # prepare
    p_prep = subparsers.add_parser("prepare", help="Prepare prompts, manifest, and cache keys")
    p_prep.set_defaults(func=cmd_prepare)

    # show-manifest
    p_man = subparsers.add_parser("show-manifest", help="Print current job manifest")
    p_man.set_defaults(func=cmd_show_manifest)

    # submit
    p_sub = subparsers.add_parser("submit", help="Submit notebook to Kaggle")
    p_sub.add_argument("--force", action="store_true", help="Force submission and quota consumption")
    p_sub.set_defaults(func=cmd_submit)

    # status
    p_stat = subparsers.add_parser("status", help="Check Kaggle execution status")
    p_stat.set_defaults(func=cmd_status)

    # logs
    p_logs = subparsers.add_parser("logs", help="Get Kaggle execution logs")
    p_logs.set_defaults(func=cmd_logs)

    # download
    p_down = subparsers.add_parser("download", help="Download Kaggle execution results")
    p_down.add_argument("--dest", type=str, help="Destination directory")
    p_down.set_defaults(func=cmd_download)

    # import-results
    p_imp = subparsers.add_parser("import-results", help="Import results from downloaded archive")
    p_imp.add_argument("--archive", type=str, help="Path to archive zip")
    p_imp.set_defaults(func=cmd_import)

    # compare
    p_comp = subparsers.add_parser("compare", help="Compare imported music candidates")
    p_comp.set_defaults(func=cmd_compare)

    # select
    p_sel = subparsers.add_parser("select", help="Select candidate as soundtrack")
    p_sel.add_argument("--candidate-id", required=True, help="Candidate ID (e.g. candidate_01)")
    p_sel.add_argument("--reason", default="", help="Reason for selection")
    p_sel.add_argument("--approved-by", default="human_director", help="Approver ID")
    p_sel.set_defaults(func=cmd_select)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main() or 0)
