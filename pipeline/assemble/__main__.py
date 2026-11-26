"""CLI entry point for the final film assembly pipeline.

Module: pipeline/assemble/__main__.py
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from pipeline.assemble.audio_mixer import build_final_audio_mix
from pipeline.assemble.config import AssemblyConfig
from pipeline.assemble.contact_sheet import generate_contact_sheet
from pipeline.assemble.timeline import build_timeline_manifest
from pipeline.assemble.validator import validate_exported_mp4
from pipeline.assemble.video_builder import render_full_film

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("pipeline.assemble")


def cmd_validate(args):
    """Inspect all final assembly inputs and media mappings."""
    print("=" * 65)
    print("VALIDATING FILM ASSEMBLY INPUTS & MAPPINGS")
    print("=" * 65)
    cfg = AssemblyConfig()
    manifest = build_timeline_manifest(cfg)

    all_ok = True
    print(f"Project:              {manifest['project']}")
    print(f"Storyboard Shot Count:{manifest['shot_count']} narrative shots")
    print(f"Total Film Duration:  {manifest['total_film_duration_s']}s (Target: {manifest['target_planned_s']}s)")
    print(f"Duration In Bounds:   {'[OK] Valid' if manifest['is_duration_valid'] else '[FAIL] Out of Bounds'}")
    print(f"Music File:           {manifest['music_path']} (SHA: {manifest['music_sha256'][:10]}...)")
    print(f"Subtitles File:       {manifest['subtitles_path']} (SHA: {manifest['subtitles_sha256'][:10]}...)")
    print(f"FFmpeg Binary:        {cfg.ffmpeg_bin}")
    print(f"FFprobe Binary:       {cfg.ffprobe_bin}")
    print("-" * 65)

    for entry in manifest["timeline"]:
        sid = entry["shot_id"]
        if sid == "end_card":
            print(f"[{entry['timeline_order']:02d}] {sid:<10}: {entry['duration_s']:>6.2f}s | Title End Card")
            continue

        v_ok = Path(entry["video_file"]).exists()
        n_ok = Path(entry["narration_file"]).exists()
        status_str = "[OK]" if (v_ok and n_ok) else "[MISSING]"
        if not (v_ok and n_ok):
            all_ok = False
        print(f"[{entry['timeline_order']:02d}] {sid:<10}: {entry['duration_s']:>6.2f}s | Video: {'OK' if v_ok else 'MISSING'} | Narr: {'OK' if n_ok else 'MISSING'} {status_str}")

    print("=" * 65)
    return 0 if all_ok else 1


def cmd_timeline(args):
    """Display the authoritative storyboard-derived timeline."""
    cfg = AssemblyConfig()
    manifest = build_timeline_manifest(cfg)

    print("=" * 80)
    print("AUTHORITATIVE FILM TIMELINE MANIFEST")
    print("=" * 80)
    print(f"{'Position':<16} | {'Shot ID':<10} | {'Duration':<10} | {'Narration':<12} | {'Crop (9:16)':<18}")
    print("-" * 80)

    for entry in manifest["timeline"]:
        pos = f"{entry['start_time_s']:05.2f}s - {entry['end_time_s']:05.2f}s"
        sid = entry["shot_id"]
        dur = f"{entry['duration_s']:.2f}s"
        narr = f"{entry['narration_duration_s']:.2f}s" if entry["narration_duration_s"] > 0 else "N/A"
        crop_mode = entry.get("crop_vertical", {}).get("mode", "default")
        print(f"{pos:<16} | {sid:<10} | {dur:<10} | {narr:<12} | {crop_mode:<18}")

    print("=" * 80)
    print(f"Total Film Duration: {manifest['total_film_duration_s']:.2f} seconds (Allowed: 60.0s - 90.0s)")

    # Save manifest to review folder
    cfg.ensure_dirs()
    with open(cfg.manifest_json, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"[OK] Manifest saved to: {cfg.manifest_json}")
    return 0


def cmd_preview(args):
    """Preview planned crop and composition decisions."""
    aspect = args.aspect
    print("=" * 70)
    print(f"PREVIEWING CROP & FRAMING DECISIONS ({aspect.upper()})")
    print("=" * 70)
    cfg = AssemblyConfig()
    manifest = build_timeline_manifest(cfg)

    for entry in manifest["timeline"]:
        sid = entry["shot_id"]
        if aspect == "horizontal":
            print(f"- {sid:<10}: 1920x1080 Native 16:9 Scaling (No crop needed, pristine composition)")
        else:
            crop = entry.get("crop_vertical", {})
            mode = crop.get("mode", "smart_crop")
            desc = crop.get("description", "")
            print(f"- {sid:<10} [{mode.upper()}]: {desc}")
    print("=" * 70)
    return 0


def cmd_audio(args):
    """Build dialogue track, mix music with sidechain ducking, and 2-pass normalize."""
    print("=" * 65)
    print("BUILDING AUDIO MIX WITH SIDECHAIN DUCKING & LOUDNORM")
    print("=" * 65)
    cfg = AssemblyConfig()
    res = build_final_audio_mix(cfg)
    norm = res["loudness_report"]

    print("[SUCCESS] Final audio mix completed.")
    print(f"Dialogue track:      {res['dialogue_wav']}")
    print(f"Ducked pre-norm mix: {res['pre_norm_wav']}")
    print(f"Final normalized:    {res['final_mix_wav']}")
    print(f"Total duration:      {res['total_duration_s']:.2f}s")
    print(f"Target Loudness:     {norm['target_integrated_lufs']} LUFS")
    print(f"Measured Loudness:   {norm['measured_integrated_lufs']:.2f} LUFS")
    print(f"Measured True Peak:  {norm['measured_true_peak_dbtp']:.2f} dBTP")
    print("=" * 65)
    return 0


def cmd_render(args):
    """Render 16:9 horizontal, 9:16 vertical, or both final films."""
    cfg = AssemblyConfig()
    cfg.ensure_dirs()
    aspect = args.aspect

    # Ensure audio mix is built
    if not cfg.final_mix_wav.exists():
        print("[INFO] Building audio mix first...")
        build_final_audio_mix(cfg)

    to_render = []
    if aspect in ("horizontal", "both"):
        to_render.append(("horizontal", cfg.horizontal_mp4))
    if aspect in ("vertical", "both"):
        to_render.append(("vertical", cfg.vertical_mp4))

    for asp, out_path in to_render:
        print("=" * 65)
        print(f"RENDERING FINAL {asp.upper()} FILM")
        print("=" * 65)
        render_full_film(
            aspect=asp,
            output_mp4=out_path,
            final_audio_wav=cfg.final_mix_wav,
            config=cfg,
        )
        print(f"[SUCCESS] Rendered: {out_path}")

        # Generate contact sheet
        cs_out = cfg.horizontal_contact_sheet if asp == "horizontal" else cfg.vertical_contact_sheet
        generate_contact_sheet(out_path, cs_out, aspect=asp, config=cfg)
        print(f"[OK] Contact sheet: {cs_out}")

    return 0


def cmd_validate_exports(args):
    """Run comprehensive technical quality checks on final MP4 exports."""
    print("=" * 70)
    print("TECHNICAL QUALITY ASSURANCE & EXPORT VALIDATION")
    print("=" * 70)
    cfg = AssemblyConfig()

    h_val = validate_exported_mp4(cfg.horizontal_mp4, "horizontal", cfg)
    v_val = validate_exported_mp4(cfg.vertical_mp4, "vertical", cfg)

    report = {
        "horizontal_validation": h_val,
        "vertical_validation": v_val,
        "all_valid": h_val["is_valid"] and v_val["is_valid"],
    }

    # Save assembly report
    cfg.ensure_dirs()
    with open(cfg.assembly_report_json, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    for val in [h_val, v_val]:
        print(f"\nTarget: {val.get('aspect', '').upper()} ({val['file']})")
        print(f"  Status:       {'[PASS] VALID' if val['is_valid'] else '[FAIL] INVALID'}")
        print(f"  Resolution:   {val.get('resolution')}")
        print(f"  Duration:     {val.get('duration_s')}s")
        print(f"  Video Codec:  {val.get('video_codec')}")
        print(f"  Audio Codec:  {val.get('audio_codec')}")
        print(f"  Loudness:     {val.get('measured_integrated_lufs')} LUFS")
        print(f"  True Peak:    {val.get('measured_true_peak_dbtp')} dBTP")
        if val.get("errors"):
            print(f"  Errors:       {val['errors']}")
        if val.get("warnings"):
            print(f"  Warnings:     {val['warnings']}")

    print("\n" + "=" * 70)
    print(f"Assembly QA Report saved to: {cfg.assembly_report_json}")
    print(f"Overall Result: {'[ALL PASS]' if report['all_valid'] else '[FAILED CHECKS]'}")
    print("=" * 70)
    return 0 if report["all_valid"] else 1


def main():
    parser = argparse.ArgumentParser(
        prog="pipeline.assemble",
        description="The Two Medicines Final Film Assembly Orchestrator",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # validate
    p_val = subparsers.add_parser("validate", help="Validate all assembly inputs")
    p_val.set_defaults(func=cmd_validate)

    # timeline
    p_time = subparsers.add_parser("timeline", help="Display authoritative timeline manifest")
    p_time.set_defaults(func=cmd_timeline)

    # preview
    p_prev = subparsers.add_parser("preview", help="Preview crop decisions")
    p_prev.add_argument("--aspect", choices=["horizontal", "vertical"], default="horizontal")
    p_prev.set_defaults(func=cmd_preview)

    # audio
    p_aud = subparsers.add_parser("audio", help="Build dialogue track, sidechain ducking, and 2-pass loudnorm")
    p_aud.set_defaults(func=cmd_audio)

    # render
    p_ren = subparsers.add_parser("render", help="Render final films")
    p_ren.add_argument("--aspect", choices=["horizontal", "vertical", "both"], default="both")
    p_ren.set_defaults(func=cmd_render)

    # validate-exports
    p_vex = subparsers.add_parser("validate-exports", help="Validate exported final MP4s")
    p_vex.set_defaults(func=cmd_validate_exports)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main() or 0)
