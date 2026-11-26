"""Build the reproducible Kaggle notebook for Wan 2.2 TI2V-5B video generation.

Script: scripts/build_notebook.py
Output: notebooks/wan_video_generation.ipynb
"""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
notebooks_dir = PROJECT_ROOT / "notebooks"
notebooks_dir.mkdir(parents=True, exist_ok=True)
notebook_path = notebooks_dir / "wan_video_generation.ipynb"

nb = {
    "cells": [],
    "metadata": {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3"
        },
        "language_info": {
            "codemirror_mode": {"name": "ipython", "version": 3},
            "file_extension": ".py",
            "mimetype": "text/x-python",
            "name": "python",
            "nbconvert_exporter": "python",
            "pygments_lexer": "ipython3",
            "version": "3.10.12"
        }
    },
    "nbformat": 4,
    "nbformat_minor": 5
}


def add_md(text: str) -> None:
    nb["cells"].append({
        "cell_type": "markdown",
        "metadata": {},
        "source": [line + "\n" for line in text.strip().split("\n")]
    })


def add_code(text: str) -> None:
    nb["cells"].append({
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [line + "\n" for line in text.strip().split("\n")]
    })


# 1. Title & Introduction
add_md("""# Wan 2.2 TI2V-5B Image-to-Video Generation Workflow
### Project: \"The Two Medicines\" (ሁለቱ መድኃኒቶች)
**Platform:** Kaggle Notebooks (GPU T4 x2 or Single Accelerator)  
**Model:** `Wan-AI/Wan2.2-TI2V-5B`  
**Task:** Image-to-Video (I2V) generation from locked storyboard keyframes  

---
### Operational Guidelines
1. **Isolated Cloud Execution:** Generation runs exclusively inside this notebook. No large model weights (~15-20 GB) or GPU compute hours are pulled to your local machine.
2. **Deterministic Inputs:** Consumes locked storyboard keyframes and motion prompts via a mounted Kaggle Dataset (`kaggle_keyframes_bundle.zip`).
3. **Hardware Transparency:** Measures available VRAM, enforces memory-saving offloading (`--offload_model True --convert_model_dtype --t5_cpu`), and tests GPU limits.
4. **Idempotence & Caching:** Skips already-generated valid shots unless `force=True`.
5. **Packaged Export:** Exports generated MP4 clips and `video_manifest.json` as a single ZIP archive for local ingestion.
""")

# 2. Section A: Environment Check
add_md("""---
## Section A: Environment Check & Hardware Diagnostics
Validates Python, PyTorch, CUDA, GPU count, VRAM per GPU, disk space, and internet connectivity before touching any dependencies.
""")

add_code("""import sys
import os
import shutil
import urllib.request
from pathlib import Path
import torch

print("=" * 60)
print("SECTION A: HARDWARE & ENVIRONMENT DIAGNOSTICS")
print("=" * 60)

# 1. Python & PyTorch version check
print(f"[OK] Python version: {sys.version.split()[0]}")
print(f"[OK] PyTorch version: {torch.__version__}")

# 2. CUDA & GPU check
cuda_available = torch.cuda.is_available()
print(f"[INFO] CUDA available: {cuda_available}")

if not cuda_available:
    raise SystemError(
        "CRITICAL: CUDA is not available. Please change notebook accelerator to GPU (Settings -> Accelerator -> GPU T4 x2)."
    )

gpu_count = torch.cuda.device_count()
print(f"[OK] Detected {gpu_count} GPU device(s):")
for i in range(gpu_count):
    props = torch.cuda.get_device_properties(i)
    vram_gb = props.total_memory / (1024 ** 3)
    print(f"  - GPU {i}: {props.name} | Total VRAM: {vram_gb:.2f} GB | Compute Capability: {props.major}.{props.minor}")

# Hardware reality warning
if gpu_count > 1:
    print("\\n[NOTE on T4 x2]: Dual T4 GPUs provide two separate 16 GB memory banks, NOT a unified 32 GB space.")
    print("                 Single-GPU execution is capped at ~15.0 GB usable VRAM per card.")

# 3. Disk space check
total_b, used_b, free_b = shutil.disk_usage("/kaggle/working")
free_gb = free_b / (1024 ** 3)
print(f"\\n[INFO] Disk space at /kaggle/working: {free_gb:.2f} GB free of {total_b / (1024 ** 3):.2f} GB total")
if free_gb < 20.0:
    print("[WARNING] Free disk space is under 20 GB. Model weights (~15-20 GB) might fill the drive.")
else:
    print("[OK] Disk space is sufficient for model weights and video outputs.")

# 4. Internet access check
try:
    urllib.request.urlopen("https://huggingface.co", timeout=5)
    print("[OK] Internet connection to Hugging Face verified.")
except Exception as e:
    raise ConnectionError(
        "CRITICAL: No internet access detected. Please enable 'Internet on' in Kaggle Notebook settings sidebar."
    )
""")

# 3. Section B: Input Preparation
add_md("""---
## Section B: Input Preparation (Mount & Verify Keyframes)
Locates the uploaded Kaggle Dataset containing the 9 production keyframes and `keyframes_manifest.json`.
""")

add_code("""import json
from PIL import Image
import IPython.display as display

print("=" * 60)
print("SECTION B: INPUT DATASET VERIFICATION")
print("=" * 60)

# Search for mounted dataset directory under /kaggle/input
candidate_dirs = [
    Path("/kaggle/input/the-two-medicines-keyframes"),
    Path("/kaggle/input/kaggle-keyframes-bundle"),
    Path("/kaggle/input"),
]

dataset_dir = None
manifest_path = None

for c in candidate_dirs:
    if (c / "keyframes_manifest.json").exists():
        dataset_dir = c
        manifest_path = c / "keyframes_manifest.json"
        break
    # Search subdirectories
    for sub in c.glob("*/keyframes_manifest.json"):
        dataset_dir = sub.parent
        manifest_path = sub
        break
    if dataset_dir:
        break

if not manifest_path or not manifest_path.exists():
    raise FileNotFoundError(
        "Could not find 'keyframes_manifest.json' in /kaggle/input. "
        "Please upload 'outputs/kaggle_keyframes_bundle.zip' as a Kaggle Dataset "
        "and attach it to this notebook via '+ Add Data'."
    )

print(f"[OK] Found dataset root: {dataset_dir}")
print(f"[OK] Found manifest:     {manifest_path}")

with open(manifest_path, "r", encoding="utf-8") as f:
    input_manifest = json.load(f)

shots_data = input_manifest.get("shots", [])
print(f"[INFO] Project: {input_manifest.get('project_title')} | Total Shots: {len(shots_data)}")

# Verify all keyframe images exist and are readable
verified_shots = []
images_dir = dataset_dir / "keyframes" if (dataset_dir / "keyframes").exists() else dataset_dir

for s in shots_data:
    img_name = s.get("image_filename", f"{s['shot_id']}.png")
    img_path = images_dir / img_name
    if not img_path.exists():
        img_path = dataset_dir / img_name
    if not img_path.exists():
        raise FileNotFoundError(f"Missing keyframe image: {img_name} in {dataset_dir}")
    
    with Image.open(img_path) as im:
        w, h = im.size
    
    s["resolved_image_path"] = str(img_path)
    verified_shots.append(s)
    print(f"  - [{s['shot_id']}] ({s['scene_id']}) {img_name} ({w}x{h}) | Seed: {s['seed']} | Motion: {s['motion_prompt'][:50]}...")

print(f"\\n[OK] All {len(verified_shots)} storyboard keyframes verified successfully!")

# Preview the first shot
preview_shot = verified_shots[0]
print(f"\\n[PREVIEW] Displaying first keyframe: {preview_shot['shot_id']}")
display.display(Image.open(preview_shot["resolved_image_path"]).resize((512, 288)))
""")

# 4. Section C: Environment Installation
add_md("""---
## Section C: Environment Installation (Wan 2.2 Codebase & Dependencies)
Installs the official Wan2.2 repository and compatible dependencies.  
*Note: This cell checks if installation has already completed to avoid redundant reinstallation.*
""")

add_code("""import subprocess

print("=" * 60)
print("SECTION C: ENVIRONMENT INSTALLATION")
print("=" * 60)

codebase_dir = Path("/kaggle/working/Wan2.2")

if not codebase_dir.exists():
    print("[INFO] Cloning official Wan-Video/Wan2.2 repository...")
    subprocess.run(["git", "clone", "https://github.com/Wan-Video/Wan2.2.git", str(codebase_dir)], check=True)
else:
    print(f"[OK] Wan2.2 repository already cloned at {codebase_dir}")

# Install requirements
requirements_flag = Path("/kaggle/working/.requirements_installed")
if not requirements_flag.exists():
    print("[INFO] Installing dependencies (this takes ~2-3 minutes)...")
    pkgs = [
        "diffusers>=0.31.0",
        "transformers>=4.48.0",
        "accelerate>=1.2.0",
        "imageio[ffmpeg]",
        "easydict",
        "ftfy",
    ]
    subprocess.run([sys.executable, "-m", "pip", "install", "-q"] + pkgs, check=True)
    
    # Check if xfuser is needed for multi-gpu
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "xfuser>=0.4.1"], check=False)
    
    requirements_flag.write_text("installed")
    print("[OK] Dependencies installed successfully.")
else:
    print("[OK] Dependencies already installed in this session.")
""")

# 5. Section D: Model Checkpoint Download
add_md("""---
## Section D: Model Download (`Wan2.2-TI2V-5B`)
Downloads the official 5B parameter Image-to-Video model checkpoint (`Wan-AI/Wan2.2-TI2V-5B`).  
*Supports resuming interrupted downloads and Hugging Face authentication tokens via Kaggle Secrets if required.*
""")

add_code("""import os
from pathlib import Path
import subprocess

print("=" * 60)
print("SECTION D: MODEL CHECKPOINT DOWNLOAD")
print("=" * 60)

MODEL_ID = "Wan-AI/Wan2.2-TI2V-5B"
MODEL_DIR = Path("/kaggle/working/models/Wan2.2-TI2V-5B")
MODEL_DIR.mkdir(parents=True, exist_ok=True)

# Resolve HF token if provided via Kaggle Secrets (never hardcoded or printed)
hf_token = os.environ.get("HF_TOKEN")
try:
    from kaggle_secrets import UserSecretsClient
    secrets = UserSecretsClient()
    hf_token = secrets.get_secret("HF_TOKEN")
    print("[INFO] Loaded HF_TOKEN from Kaggle Secrets.")
except Exception:
    pass

# Check if model already downloaded
checkpoint_files = list(MODEL_DIR.glob("*.safetensors")) + list(MODEL_DIR.glob("*.bin")) + list(MODEL_DIR.glob("*.pth"))
if checkpoint_files:
    print(f"[OK] Model weights already present in {MODEL_DIR} ({len(checkpoint_files)} checkpoint files found).")
else:
    print(f"[INFO] Downloading {MODEL_ID} to {MODEL_DIR}...")
    cmd = [
        "huggingface-cli", "download",
        MODEL_ID,
        "--local-dir", str(MODEL_DIR),
        "--resume-download",
    ]
    if hf_token:
        cmd.extend(["--token", hf_token])
    
    res = subprocess.run(cmd)
    if res.returncode != 0:
        raise RuntimeError("Model download failed. Please check internet connection and HF token if required.")
    print("[OK] Model download completed successfully!")
""")

# 6. Section E: Single-Shot Generation Engine
add_md("""---
## Section E: Single-Shot Generation Engine
Modular image-to-video inference function.  
Enforces strict memory-saving parameters (`--offload_model True --convert_model_dtype --t5_cpu`) required to run on Kaggle GPU memory.
""")

add_code("""import time
import subprocess
from pathlib import Path
from typing import Dict, Any

OUTPUT_DIR = Path("/kaggle/working/outputs/video")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def generate_video_shot(
    shot_spec: Dict[str, Any],
    model_dir: Path = MODEL_DIR,
    codebase_dir: Path = Path("/kaggle/working/Wan2.2"),
    output_dir: Path = OUTPUT_DIR,
    resolution: str = "1280*704",
    num_frames: int = 81,
    fps: int = 16,
    multi_gpu: bool = False,
    force: bool = False,
) -> Dict[str, Any]:
    \"\"\"Run Wan 2.2 image-to-video inference for a single storyboard shot.\"\"\"
    shot_id = shot_spec["shot_id"]
    scene_id = shot_spec["scene_id"]
    motion_prompt = shot_spec["motion_prompt"]
    input_image_path = Path(shot_spec["resolved_image_path"])
    seed = shot_spec.get("seed", 42000)
    
    output_mp4 = output_dir / f"{shot_id}.mp4"
    
    if output_mp4.exists() and output_mp4.stat().st_size > 10000 and not force:
        print(f"[SKIP] {shot_id} already exists ({output_mp4.stat().st_size} bytes). Use force=True to regenerate.")
        return {
            "shot_id": shot_id,
            "scene_id": scene_id,
            "status": "cached",
            "output_path": str(output_mp4),
            "latency_s": 0.0,
        }
    
    print(f"\\n[GENERATING] {shot_id} ({scene_id})...")
    print(f"  Input Keyframe: {input_image_path}")
    print(f"  Motion Prompt:  {motion_prompt}")
    print(f"  Seed:           {seed}")
    print(f"  Resolution:     {resolution} | Frames: {num_frames} | FPS: {fps}")
    
    start_time = time.perf_counter()
    
    # Construct official generate.py execution command
    if not multi_gpu:
        cmd = [
            sys.executable, str(codebase_dir / "generate.py"),
            "--task", "ti2v-5B",
            "--size", resolution,
            "--ckpt_dir", str(model_dir),
            "--image", str(input_image_path),
            "--prompt", motion_prompt,
            "--base_seed", str(seed),
            "--offload_model", "True",
            "--convert_model_dtype",
            "--t5_cpu",
        ]
    else:
        # Multi-GPU FSDP mode across dual T4s
        cmd = [
            "torchrun", "--nproc_per_node=2", str(codebase_dir / "generate.py"),
            "--task", "ti2v-5B",
            "--size", resolution,
            "--ckpt_dir", str(model_dir),
            "--image", str(input_image_path),
            "--prompt", motion_prompt,
            "--base_seed", str(seed),
            "--dit_fsdp",
            "--t5_fsdp",
            "--ulysses_size", "2",
        ]
    
    try:
        proc = subprocess.run(cmd, cwd=str(codebase_dir), capture_output=True, text=True, check=True)
        latency_s = round(time.perf_counter() - start_time, 2)
        print(f"[OK] Generation finished for {shot_id} in {latency_s}s")
        
        # Check generated output
        generated_candidates = list(codebase_dir.glob("*.mp4")) + list(output_dir.glob(f"*{shot_id}*.mp4"))
        if generated_candidates:
            latest_video = max(generated_candidates, key=os.path.getmtime)
            shutil.copy2(latest_video, output_mp4)
            print(f"[SAVED] Output copied to {output_mp4}")
        
        return {
            "shot_id": shot_id,
            "scene_id": scene_id,
            "status": "success",
            "output_path": str(output_mp4),
            "latency_s": latency_s,
            "resolution": resolution,
            "fps": fps,
        }
    except subprocess.CalledProcessError as e:
        latency_s = round(time.perf_counter() - start_time, 2)
        print(f"[ERROR] Generation failed for {shot_id} after {latency_s}s: {e}")
        print(f"Stderr: {e.stderr[-500:] if e.stderr else 'No stderr'}")
        return {
            "shot_id": shot_id,
            "scene_id": scene_id,
            "status": "failed",
            "error": str(e),
            "latency_s": latency_s,
        }
""")

# 7. Section F: Batch Generation Controller
add_md("""---
## Section F: Batch Generation Controller
Allows running a single test shot (recommended first step) or batch processing all 9 storyboard shots with failure tolerance.
""")

add_code("""print("=" * 60)
print("SECTION F: BATCH GENERATION CONTROLLER")
print("=" * 60)

# Configure run mode:
# 'single': Generate exactly one shot (e.g. shot_01) to verify GPU memory and output quality.
# 'all':    Generate all 9 storyboard shots sequentially.
RUN_MODE = 'single'  # Change to 'all' when ready for full batch
TARGET_SHOT_ID = 'shot_01'
FORCE_REGENERATE = False

shots_to_run = [s for s in verified_shots if s['shot_id'] == TARGET_SHOT_ID] if RUN_MODE == 'single' else verified_shots

print(f"[INFO] Selected mode: '{RUN_MODE}' | Shots in queue: {len(shots_to_run)}")

results_summary = []
for idx, shot in enumerate(shots_to_run, 1):
    print(f"\\n--- Processing {idx}/{len(shots_to_run)}: {shot['shot_id']} ---")
    res = generate_video_shot(
        shot_spec=shot,
        resolution="1280*704",
        num_frames=81,
        fps=16,
        force=FORCE_REGENERATE,
    )
    results_summary.append(res)

print("\\n" + "=" * 60)
print("BATCH RUN RESULTS SUMMARY:")
for r in results_summary:
    status_icon = "[OK]" if r["status"] in ("success", "cached") else "[FAIL]"
    print(f"  {status_icon} {r['shot_id']}: {r['status']} ({r.get('latency_s', 0)}s)")
print("=" * 60)
""")

# 8. Section G: Export, Packaging & Download
add_md("""---
## Section G: Export, Metadata Packaging & Download
Collects all generated MP4 files and companion `video_manifest.json` into a single downloadable ZIP archive:  
`/kaggle/working/outputs/the_two_medicines_videos.zip`
""")

add_code("""import json
import zipfile
from datetime import datetime, timezone

print("=" * 60)
print("SECTION G: PACKAGING & EXPORT")
print("=" * 60)

video_files = list(OUTPUT_DIR.glob("*.mp4"))
print(f"[INFO] Found {len(video_files)} generated video file(s) in {OUTPUT_DIR}")

# Build export manifest
manifest_export = {
    "project": "The Two Medicines",
    "model": MODEL_ID,
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "total_videos": len(video_files),
    "shots": {}
}

for vf in video_files:
    shot_id = vf.stem
    manifest_export["shots"][shot_id] = {
        "shot_id": shot_id,
        "filename": vf.name,
        "file_size_bytes": vf.stat().st_size,
    }

manifest_out_path = OUTPUT_DIR / "video_manifest.json"
with open(manifest_out_path, "w", encoding="utf-8") as f:
    json.dump(manifest_export, f, indent=2)

print(f"[OK] Saved export manifest: {manifest_out_path}")

# Create downloadable ZIP
zip_export_path = Path("/kaggle/working/outputs/the_two_medicines_videos.zip")
with zipfile.ZipFile(zip_export_path, "w", zipfile.ZIP_DEFLATED) as zf:
    zf.write(manifest_out_path, arcname="video_manifest.json")
    for vf in video_files:
        zf.write(vf, arcname=vf.name)

print(f"[SUCCESS] Created ZIP archive: {zip_export_path} ({zip_export_path.stat().st_size / (1024**2):.2f} MB)")
print("\\nDownload Instructions:")
print("1. Look at the right sidebar under 'Output' -> '/kaggle/working/outputs/'")
print("2. Click the three dots next to 'the_two_medicines_videos.zip' and select 'Download'.")
print("3. Place the downloaded ZIP into your local repository's 'outputs/' folder.")
print("4. Run: python pipeline/video_import.py outputs/the_two_medicines_videos.zip")
""")

with open(notebook_path, "w", encoding="utf-8") as f:
    json.dump(nb, f, indent=2)

print(f"[OK] Successfully built {notebook_path}")
