# Kaggle API & Wan 2.2 Video Generation Setup Guide

This guide details the complete configuration, verification, execution, and troubleshooting workflow for generating AI video clips on Kaggle GPU instances using the **Wan 2.2 TI2V-5B** model for the historical short film *ሁለቱ መድኃኒቶች — The Two Medicines*.

---

## 1. Prerequisites & Account Setup

1. **Kaggle Account**: Create or log in to [Kaggle](https://www.kaggle.com).
2. **Phone Verification**: Kaggle requires phone verification to unlock GPU accelerators (T4 x2, P100) and external internet access.
   - Go to **Account Settings** -> **Phone verification** -> Verify mobile number.
3. **Weekly GPU Quota**: Kaggle provides ~30 hours of free GPU accelerator time per week (resets weekly).

---

## 2. API Credentials Configuration

Kaggle credentials can be configured using one of the following methods (in priority order):

### Option A: Environment File (`.env`) [Recommended]
Add your credentials to `.env` in the repository root:
```env
# Modern API Token (e.g. from Kaggle Settings -> Create New Token)
KAGGLE_API_TOKEN=your_token_here

# Alternatively, legacy username + key:
KAGGLE_USERNAME=your_kaggle_username
KAGGLE_KEY=your_kaggle_api_key_32_hex_chars
```

### Option B: Kaggle Config Directory (`kaggle.json`)
Download `kaggle.json` from **Kaggle -> Settings -> API -> Create New Token** and place it in:
- **Windows**: `%USERPROFILE%\.kaggle\kaggle.json` (e.g. `C:\Users\<username>\.kaggle\kaggle.json`)
- **Linux/macOS**: `~/.kaggle/kaggle.json`
- Ensure file permissions: `chmod 600 ~/.kaggle/kaggle.json`

> [!CAUTION]
> Never commit `kaggle.json` or unredacted API tokens to version control. The repository `.gitignore` automatically excludes `kaggle.json` and `.kaggle/`.

---

## 3. Kaggle CLI Installation & Local Validation

The orchestrator requires the official Kaggle CLI.

1. **Install Kaggle CLI**:
   ```powershell
   pip install kaggle
   ```

2. **Verify Configuration & Auth (Zero GPU quota consumed)**:
   ```powershell
   python -m pipeline.video.kaggle_workflow validate
   ```
   This command validates:
   - Kaggle CLI installation and version
   - API credentials and authentication against Kaggle endpoints
   - Storyboard integrity (`storyboard.json` containing 9 valid shots)
   - Existence of all 9 production keyframes in `assets/keyframes/`
   - Notebook presence at `notebooks/wan_video_generation.ipynb`

---

## 4. End-to-End Orchestrator Workflow

The orchestrator (`pipeline/video/kaggle_workflow.py`) provides safe, modular subcommands:

### Step 1: Prepare Local Input Bundle
Packages production keyframes and shot manifest without uploading:
```powershell
python -m pipeline.video.kaggle_workflow prepare
```
- Creates `outputs/kaggle_bundle/` containing `keyframes_manifest.json`, `dataset-metadata.json`, and all 9 PNG keyframes.
- Generates `outputs/kaggle_keyframes_bundle.zip`.

### Step 2: Upload Private Dataset to Kaggle
Uploads or versions the private dataset on Kaggle:
```powershell
# For first-time dataset creation:
python -m pipeline.video.kaggle_workflow upload --new

# For subsequent updates:
python -m pipeline.video.kaggle_workflow upload --message "Updated prompt parameters"
```

### Step 3: Push Notebook (Code Only)
Pushes `notebooks/wan_video_generation.ipynb` and metadata to Kaggle without triggering GPU execution:
```powershell
python -m pipeline.video.kaggle_workflow push-notebook
```

### Step 4: Submit Video Generation Run (Explicit GPU Execution)
> [!WARNING]
> This command submits the notebook for execution on Kaggle GPU instances and consumes GPU quota.

```powershell
# Recommended First Test: Generate single shot (shot_01)
python -m pipeline.video.kaggle_workflow run --shot-id shot_01 --mode single

# Run all 9 shots sequentially:
python -m pipeline.video.kaggle_workflow run --mode all
```

### Step 5: Monitor Execution Status
Polls kernel status without consuming any GPU quota:
```powershell
python -m pipeline.video.kaggle_workflow status
```
Possible statuses: `queued`, `running`, `complete`, `error`.

### Step 6: Download Generated Outputs
Downloads generated videos, metadata, and telemetry once the kernel reaches `complete`:
```powershell
python -m pipeline.video.kaggle_workflow download
```
Outputs are saved into `outputs/kaggle_video_outputs/wan_outputs.zip`.

### Step 7: Ingest and Validate Videos Locally
Extracts videos, verifies MP4 headers and frame dimensions, checks against storyboard requirements, and updates local cache:
```powershell
python -m pipeline.video.kaggle_workflow import-outputs
```
- Copies approved MP4 clips into `assets/video/<shot_id>/<shot_id>.mp4`.
- Saves per-shot metadata to `assets/video/<shot_id>/<shot_id>_meta.json`.

### Step 8: View Generation & Telemetry Report
Displays a summary table of imported videos and metrics:
```powershell
python -m pipeline.video.kaggle_workflow report
```

---

## 5. Kaggle Notebook Hardware Settings & Limits

When opening or configuring the notebook in the Kaggle web UI:
- **Accelerator**: **GPU T4 x2** (Dual NVIDIA Tesla T4 16GB) or **GPU P100** (16GB).
  - *Note on Wan 2.2 TI2V-5B*: The dual T4 configuration requires FSDP sequence parallelism (`torchrun --nproc_per_node=2 generate.py --dit_fsdp --t5_fsdp --ulysses_size 2`) because each T4 provides an independent 15 GB usable pool.
- **Internet**: **Enabled (Required)** for downloading Hugging Face weights and repository dependencies.
- **Session Timeout**: Interactive sessions terminate after 60 minutes of inactivity; background batch runs allow up to 9–12 hours wall-clock time.

---

## 6. Troubleshooting Common Issues

| Issue / Error | Cause | Resolution |
| :--- | :--- | :--- |
| `401 Unauthorized` | Invalid `KAGGLE_API_TOKEN` or `KAGGLE_KEY`. | Regenerate API token in Kaggle Account Settings and update `.env`. |
| `kaggle: command not found` | Kaggle CLI not in PATH. | Run `pip install kaggle` in the active Python environment. |
| `CUDA out of memory` | Model exceeded GPU VRAM limit on single T4. | Ensure FSDP sequence parallelism is enabled with `--dit_fsdp --t5_fsdp --ulysses_size 2`, or use single GPU with CPU offloading (`--offload_model True --t5_cpu`). |
| `Dataset not found (404)` | Private dataset slug mismatch or not uploaded. | Run `python -m pipeline.video.kaggle_workflow upload --new` first. |
| `Notebook internet disabled` | Internet toggle disabled in Kaggle kernel metadata. | Ensure `"enable_internet": "true"` in `kernel-metadata.json`. |
