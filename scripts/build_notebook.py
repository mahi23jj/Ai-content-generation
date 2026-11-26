"""
build_notebook.py
Generates notebooks/wan_video_generation.ipynb with complete hardware diagnostics,
model download, GPUSampler telemetry, Wan 2.2 TI2V-5B inference, batch controller,
and structured output packaging.
"""

import json
from pathlib import Path

def create_notebook():
    cells = []

    def md(source):
        return {
            "cell_type": "markdown",
            "metadata": {},
            "source": [line + "\n" for line in source.strip().split("\n")]
        }

    def code(source):
        return {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [line + "\n" for line in source.strip().split("\n")]
        }

    # Cell 1: Header Markdown
    cells.append(md("""# Wan 2.2 TI2V-5B Video Generation: The Two Medicines (ሁለቱ መድኃኒቶች)

This notebook implements an automated, reproducible Image-to-Video (I2V) workflow using **Wan 2.2 TI2V-5B** for the historical short film *ሁለቱ መድኃኒቶች* (The Two Medicines).

### Workflow Overview:
1. **Hardware & Environment Diagnostics**: Detect GPU configuration (Dual T4 vs single A100/P100), driver version, and VRAM limits.
2. **Dataset Mounting & Verification**: Mounts `two-medicines-bundle` input dataset and previews approved keyframes.
3. **Repository & Dependencies**: Clones official `Wan-Video/Wan2.1` repo, installs pinned dependencies, and configures FlashAttention/FSDP.
4. **Model Download**: Downloads `Wan-AI/Wan2.2-TI2V-5B` weights using `huggingface_hub`.
5. **Telemetry & Inference**: Executes video generation with continuous background `GPUSampler` monitoring (sampling `nvidia-smi` GPU util, VRAM, temp, power draw in Watts, and PyTorch peak VRAM stats).
6. **Packaging & Export**: Packages generated videos (`wan_outputs/videos/`), per-shot metadata (`wan_outputs/metadata/`), telemetry logs (`wan_outputs/monitoring/`), and overall `generation_summary.json` into `wan_outputs.zip` for download via Kaggle CLI.
"""))

    # Cell 2: Hardware Diagnostics Code
    cells.append(code("""# Section 1: Hardware & Environment Diagnostics
import os
import sys
import subprocess
import json
import time
from pathlib import Path

print("=" * 60)
print("HARDWARE & ENVIRONMENT DIAGNOSTICS")
print("=" * 60)

try:
    import torch
    cuda_avail = torch.cuda.is_available()
    device_count = torch.cuda.device_count()
    torch_version = torch.__version__
    print(f"PyTorch Version: {torch_version}")
    print(f"CUDA Available: {cuda_avail}")
    print(f"CUDA Device Count: {device_count}")
    
    devices = []
    for i in range(device_count):
        props = torch.cuda.get_device_properties(i)
        vram_gb = props.total_memory / (1024**3)
        devices.append({"id": i, "name": props.name, "vram_gb": round(vram_gb, 2)})
        print(f"  [GPU {i}] {props.name} - Total VRAM: {vram_gb:.2f} GB")
except ImportError:
    print("[WARN] torch not installed yet.")
    cuda_avail = False
    device_count = 0
    devices = []

# nvidia-smi diagnostics
print("\\n--- nvidia-smi output ---")
try:
    smi = subprocess.check_output(["nvidia-smi"], stderr=subprocess.STDOUT, text=True)
    print(smi)
except Exception as e:
    print(f"[WARN] nvidia-smi failed: {e}")

# Recommended execution mode check
if device_count >= 2:
    print("[INFO] Multi-GPU environment detected. Recommend FSDP sequence parallelism (DIT FSDP + T5 FSDP).")
elif device_count == 1:
    vram = devices[0]["vram_gb"] if devices else 0
    if vram >= 24:
        print(f"[INFO] High-VRAM GPU detected ({vram} GB). Single GPU offload mode supported.")
    else:
        print(f"[WARN] Single GPU with {vram} GB VRAM detected. Wan 2.2 5B requires >=24GB or dual T4 FSDP offload.")
else:
    print("[ERROR] No CUDA GPUs detected. Enable GPU accelerator in Kaggle Notebook Settings.")
"""))

    # Cell 3: Dataset Mounting & Preview Markdown
    cells.append(md("""## Section 2: Input Dataset Mount & Verification
Verify that the uploaded Kaggle dataset `two-medicines-bundle` is mounted at `/kaggle/input/two-medicines-bundle` (or fallback search).
"""))

    # Cell 4: Dataset Mounting Code
    cells.append(code("""# Section 2: Locate and Inspect Input Bundle
import glob
from PIL import Image

def find_bundle_dir():
    candidates = [
        Path("/kaggle/input/two-medicines-bundle"),
        Path("/kaggle/input/two_medicines_bundle"),
        Path("../input/two-medicines-bundle"),
        Path("../input/two_medicines_bundle"),
        Path("assets/kaggle_bundle")
    ]
    for c in candidates:
        if c.exists() and (c / "manifest.json").exists():
            return c
    # Fallback search
    matches = list(Path("/kaggle/input").glob("**/manifest.json"))
    if matches:
        return matches[0].parent
    return None

BUNDLE_DIR = find_bundle_dir()
if BUNDLE_DIR is None:
    raise FileNotFoundError("Could not find two-medicines-bundle dataset with manifest.json. Ensure input dataset is attached.")

print(f"[SUCCESS] Found bundle directory at: {BUNDLE_DIR}")

manifest_path = BUNDLE_DIR / "manifest.json"
with open(manifest_path, "r", encoding="utf-8") as f:
    manifest = json.load(f)

print(f"Project: {manifest.get('project')}")
print(f"Total Shots: {manifest.get('total_shots')}")

shots_data = manifest.get("shots", [])
print(f"Loaded {len(shots_data)} shot definitions:")
for s in shots_data:
    img_path = BUNDLE_DIR / s["keyframe_bundle_path"]
    status = "EXISTS" if img_path.exists() else "MISSING"
    print(f"  - Shot {s['shot_id']} ({s['scene_id']}): {img_path.name} [{status}]")
"""))

    # Cell 5: Setup & Dependencies Markdown
    cells.append(md("""## Section 3: Repository Setup & Dependencies
Clone the official Wan repository, install PyTorch dependencies, huggingface_hub, and auxiliary tools.
"""))

    # Cell 6: Setup & Dependencies Code
    cells.append(code("""# Section 3: Clone Repo & Install Requirements
import subprocess
import os

WORKSPACE_DIR = Path("/kaggle/working")
REPO_DIR = WORKSPACE_DIR / "Wan2.1"

if not REPO_DIR.exists():
    print("Cloning Wan2.1 repository...")
    subprocess.run(["git", "clone", "https://github.com/Wan-Video/Wan2.1.git", str(REPO_DIR)], check=True)
else:
    print("Wan2.1 repository already cloned.")

print("Installing required Python packages...")
pkgs = [
    "huggingface_hub",
    "diffusers>=0.30.0",
    "transformers>=4.40.0",
    "accelerate>=0.30.0",
    "einops",
    "sentencepiece",
    "decord",
    "imageio[ffmpeg]",
    "pandas"
]
subprocess.run([sys.executable, "-m", "pip", "install", "-q"] + pkgs, check=True)
print("[SUCCESS] Dependencies installed.")
"""))

    # Cell 7: Model Download Markdown
    cells.append(md("""## Section 4: Model Download
Download weights for `Wan-AI/Wan2.2-TI2V-5B` from Hugging Face Hub into Kaggle local storage.
"""))

    # Cell 8: Model Download Code
    cells.append(code("""# Section 4: Download Wan 2.2 TI2V-5B Weights
from huggingface_hub import snapshot_download

MODEL_ID = "Wan-AI/Wan2.2-TI2V-5B"
LOCAL_MODEL_DIR = Path("/kaggle/working/models/Wan2.2-TI2V-5B")
LOCAL_MODEL_DIR.mkdir(parents=True, exist_ok=True)

print(f"Checking / downloading weights for {MODEL_ID} to {LOCAL_MODEL_DIR}...")
# In Kaggle environment, download the model weights (will skip if already downloaded)
# Note: For offline test or preparation, verify local model directory
try:
    snapshot_download(
        repo_id=MODEL_ID,
        local_dir=str(LOCAL_MODEL_DIR),
        ignore_patterns=["*.pt", "*.bin"] if False else None,
        max_workers=4
    )
    print(f"[SUCCESS] Model weights verified at {LOCAL_MODEL_DIR}")
except Exception as e:
    print(f"[WARN] Hugging Face download failed or offline: {e}")
    print("If testing locally or offline, ensure weights are pre-cached.")
"""))

    # Cell 9: Telemetry & Sampling Markdown
    cells.append(md("""## Section 5: Telemetry Engine (`GPUSampler`) & Inference Runner
The `GPUSampler` background thread continuously samples `nvidia-smi` metrics (GPU util %, VRAM used/free, temp, power draw in Watts) at regular intervals (default 1.0s). PyTorch CUDA peak memory stats are also tracked per-shot.
"""))

    # Cell 10: Telemetry & Sampling Code
    cells.append(code("""# Section 5: GPUSampler Implementation
import threading
import time
import csv

class GPUSampler:
    \"\"\"Background thread to sample nvidia-smi stats during generation.\"\"\"
    def __init__(self, sample_interval_s=1.0):
        self.interval = sample_interval_s
        self.samples = []
        self._running = False
        self._thread = None

    def _sample(self):
        query = "index,utilization.gpu,memory.used,memory.free,temperature.gpu,power.draw"
        cmd = [
            "nvidia-smi",
            f"--query-gpu={query}",
            "--format=csv,noheader,nounits"
        ]
        try:
            out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True)
            t = time.time()
            for line in out.strip().split("\\n"):
                if not line.strip():
                    continue
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 6:
                    self.samples.append({
                        "timestamp": t,
                        "gpu_index": int(parts[0]),
                        "gpu_util_pct": float(parts[1]) if parts[1] != "[Not Supported]" else 0.0,
                        "memory_used_mb": float(parts[2]) if parts[2] != "[Not Supported]" else 0.0,
                        "memory_free_mb": float(parts[3]) if parts[3] != "[Not Supported]" else 0.0,
                        "temp_c": float(parts[4]) if parts[4] != "[Not Supported]" else 0.0,
                        "power_watts": float(parts[5]) if parts[5] != "[Not Supported]" else 0.0,
                    })
        except Exception:
            pass

    def _run(self):
        while self._running:
            self._sample()
            time.sleep(self.interval)

    def start(self):
        self.samples = []
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)

    def get_summary(self, elapsed_s):
        if not self.samples:
            return {
                "sample_count": 0,
                "peak_vram_mb": 0.0,
                "mean_gpu_util_pct": 0.0,
                "peak_gpu_util_pct": 0.0,
                "mean_power_watts": 0.0,
                "estimated_energy_wh": 0.0,
            }
        vrams = [s["memory_used_mb"] for s in self.samples]
        utils = [s["gpu_util_pct"] for s in self.samples]
        powers = [s["power_watts"] for s in self.samples if s["power_watts"] > 0]

        mean_p = sum(powers) / len(powers) if powers else 0.0
        energy_wh = (mean_p * (elapsed_s / 3600.0))

        return {
            "sample_count": len(self.samples),
            "peak_vram_mb": max(vrams) if vrams else 0.0,
            "mean_gpu_util_pct": round(sum(utils) / len(utils), 2) if utils else 0.0,
            "peak_gpu_util_pct": max(utils) if utils else 0.0,
            "mean_power_watts": round(mean_p, 2),
            "estimated_energy_wh": round(energy_wh, 4),
        }

    def export_csv(self, file_path):
        if not self.samples:
            return
        keys = ["timestamp", "gpu_index", "gpu_util_pct", "memory_used_mb", "memory_free_mb", "temp_c", "power_watts"]
        with open(file_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(self.samples)
"""))

    # Cell 11: Generation Runner Function
    cells.append(code("""# Section 5.2: Video Generation Function
OUTPUT_BASE = Path("/kaggle/working/wan_outputs")
OUTPUT_VIDEOS = OUTPUT_BASE / "videos"
OUTPUT_META = OUTPUT_BASE / "metadata"
OUTPUT_MON = OUTPUT_BASE / "monitoring"

for p in [OUTPUT_VIDEOS, OUTPUT_META, OUTPUT_MON]:
    p.mkdir(parents=True, exist_ok=True)

def generate_shot_video(shot_info, bundle_dir, dry_run=False):
    \"\"\"Generates video for a single shot with full telemetry.\"\"\"
    shot_id = shot_info["shot_id"]
    scene_id = shot_info["scene_id"]
    img_rel = shot_info["keyframe_bundle_path"]
    input_image_path = bundle_dir / img_rel
    prompt = shot_info["video_prompt"]
    
    out_video_name = f"{shot_id}.mp4"
    out_video_path = OUTPUT_VIDEOS / out_video_name
    meta_json_path = OUTPUT_META / f"{shot_id}_meta.json"
    telemetry_csv_path = OUTPUT_MON / f"{shot_id}_gpu.csv"

    print(f"\\n{'='*50}")
    print(f"STARTING GENERATION: Shot {shot_id} ({scene_id})")
    print(f"Prompt: {prompt}")
    print(f"Input image: {input_image_path}")
    print(f"{'='*50}")

    if not input_image_path.exists():
        raise FileNotFoundError(f"Keyframe not found: {input_image_path}")

    # PyTorch memory reset
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()

    sampler = GPUSampler(sample_interval_s=1.0)
    sampler.start()
    t_start = time.time()

    success = False
    error_msg = None

    try:
        if dry_run:
            print("[DRY RUN] Simulating video generation...")
            time.sleep(2)
            # Create a mock video file for pipeline testing
            with open(out_video_path, "wb") as f:
                f.write(b"MOCK_MP4_CONTENT")
            success = True
        else:
            # Build inference command
            # Detect multi-GPU FSDP vs single GPU
            device_count = torch.cuda.device_count() if torch.cuda.is_available() else 0
            
            if device_count >= 2:
                # FSDP Sequence Parallelism for dual T4
                cmd = [
                    "torchrun", "--nproc_per_node=2",
                    str(REPO_DIR / "generate.py"),
                    "--task", "ti2v-5B",
                    "--size", "1280*720",
                    "--ckpt_dir", str(LOCAL_MODEL_DIR),
                    "--image", str(input_image_path),
                    "--prompt", prompt,
                    "--dit_fsdp", "--t5_fsdp",
                    "--ulysses_size", "2",
                    "--sample_shift", "3.0",
                    "--sample_guide_scale", "5.0",
                    "--output_file", str(out_video_path)
                ]
            else:
                # Single GPU offload command
                cmd = [
                    sys.executable, str(REPO_DIR / "generate.py"),
                    "--task", "ti2v-5B",
                    "--size", "1280*720",
                    "--ckpt_dir", str(LOCAL_MODEL_DIR),
                    "--image", str(input_image_path),
                    "--prompt", prompt,
                    "--offload_model", "True",
                    "--convert_model_dtype",
                    "--t5_cpu",
                    "--sample_shift", "3.0",
                    "--sample_guide_scale", "5.0",
                    "--output_file", str(out_video_path)
                ]

            print(f"Running command: {' '.join(cmd)}")
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                error_msg = f"Inference failed with code {res.returncode}: {res.stderr[-500:]}"
                print(f"[ERROR] {error_msg}")
            else:
                success = True
                print(f"[SUCCESS] Generated video at {out_video_path}")

    except Exception as e:
        error_msg = str(e)
        print(f"[EXCEPTION] {error_msg}")
    finally:
        t_end = time.time()
        sampler.stop()

    elapsed_s = t_end - t_start
    telemetry_summary = sampler.get_summary(elapsed_s)
    sampler.export_csv(telemetry_csv_path)

    # PyTorch peak memory stats
    pytorch_peak_mb = 0.0
    if torch.cuda.is_available():
        pytorch_peak_mb = torch.cuda.max_memory_allocated() / (1024**2)

    meta = {
        "shot_id": shot_id,
        "scene_id": scene_id,
        "model": MODEL_ID,
        "success": success,
        "error": error_msg,
        "video_file": out_video_name if success else None,
        "elapsed_seconds": round(elapsed_s, 2),
        "input_image": str(input_image_path.name),
        "prompt": prompt,
        "hardware_telemetry": {
            **telemetry_summary,
            "pytorch_peak_vram_mb": round(pytorch_peak_mb, 2),
            "telemetry_csv": telemetry_csv_path.name
        }
    }

    with open(meta_json_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    return meta
"""))

    # Cell 12: Batch Generation Controller Markdown
    cells.append(md("""## Section 6: Batch Generation Controller
Control generation via target selector:
- `EXEC_MODE = "single"`: Test single shot (defaults to `shot_01`).
- `EXEC_MODE = "selected"`: Run a list of target shots.
- `EXEC_MODE = "all"`: Run all 9 storyboard shots sequentially.
"""))

    # Cell 13: Batch Generation Controller Code
    cells.append(code("""# Section 6: Batch Controller
EXEC_MODE = "single"    # Options: "single", "selected", "all"
TARGET_SHOTS = ["shot_01"] # For "single" or "selected"
DRY_RUN = False          # Set to True for testing packaging without running model

shots_to_run = []
if EXEC_MODE == "single":
    target_id = TARGET_SHOTS[0] if TARGET_SHOTS else "shot_01"
    shots_to_run = [s for s in shots_data if s["shot_id"] == target_id]
elif EXEC_MODE == "selected":
    shots_to_run = [s for s in shots_data if s["shot_id"] in TARGET_SHOTS]
elif EXEC_MODE == "all":
    shots_to_run = shots_data

print(f"Controller Mode: {EXEC_MODE} | Total to process: {len(shots_to_run)}")

results = []
for idx, s in enumerate(shots_to_run, 1):
    print(f"\\nProcessing [{idx}/{len(shots_to_run)}]: {s['shot_id']}")
    res = generate_shot_video(s, BUNDLE_DIR, dry_run=DRY_RUN)
    results.append(res)

# Overall summary
summary_data = {
    "project": manifest.get("project"),
    "timestamp": time.time(),
    "execution_mode": EXEC_MODE,
    "total_attempted": len(shots_to_run),
    "total_success": sum(1 for r in results if r["success"]),
    "results": results
}

summary_path = OUTPUT_BASE / "generation_summary.json"
with open(summary_path, "w", encoding="utf-8") as f:
    json.dump(summary_data, f, indent=2)

print("\\n" + "=" * 60)
print(f"BATCH COMPLETE: {summary_data['total_success']}/{summary_data['total_attempted']} succeeded.")
print(f"Summary written to: {summary_path}")
print("=" * 60)
"""))

    # Cell 14: Packaging & Export Markdown
    cells.append(md("""## Section 7: Output Packaging & Download Preparation
Create a unified zip archive `wan_outputs.zip` containing all generated videos, metadata, and telemetry logs for download to local project.
"""))

    # Cell 15: Packaging & Export Code
    cells.append(code("""# Section 7: Zip Archive Creation
import shutil

ZIP_OUTPUT = Path("/kaggle/working/wan_outputs")
ZIP_DEST = Path("/kaggle/working/wan_outputs.zip")

if ZIP_OUTPUT.exists():
    print(f"Compressing {ZIP_OUTPUT} -> {ZIP_DEST}...")
    shutil.make_archive(
        base_name=str(ZIP_OUTPUT),
        format="zip",
        root_dir=str(ZIP_OUTPUT)
    )
    if ZIP_DEST.exists():
        size_mb = ZIP_DEST.stat().st_size / (1024**2)
        print(f"[SUCCESS] Archive created: {ZIP_DEST} ({size_mb:.2f} MB)")
        print("Ready for download via Kaggle API / CLI:")
        print("kaggle kernels output <username>/<kernel_slug> -p outputs/kaggle_video_outputs")
    else:
        print("[ERROR] Archive failed to create.")
else:
    print("[WARN] No wan_outputs directory found to archive.")
"""))

    nb = {
        "cells": cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3"
            },
            "language_info": {
                "name": "python",
                "version": "3.10.0"
            }
        },
        "nbformat": 4,
        "nbformat_minor": 4
    }

    out_file = Path("notebooks/wan_video_generation.ipynb")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(nb, f, indent=2)

    print(f"[SUCCESS] Notebook successfully written to {out_file}")

if __name__ == "__main__":
    create_notebook()
