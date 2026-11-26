# Implementation Plan: Wan 2.2 Video Generation Workflow Using Kaggle API

## Architecture Overview
The workflow bridges local development and cloud Kaggle GPU execution through the official Kaggle CLI and API:

```
[Local Storyboard & Keyframes]
         │
         ▼
[pipeline.video.kaggle_workflow prepare]
  - Validates keyframes & motion prompts
  - Generates keyframes_manifest.json
  - Creates outputs/kaggle_keyframes_bundle.zip & dataset-metadata.json
         │
         ▼
[pipeline.video.kaggle_workflow upload]
  - Uploads / versions private Kaggle dataset via Kaggle CLI
         │
         ▼
[pipeline.video.kaggle_workflow push / run]
  - Configures run parameters (shot_id, mode, force)
  - Pushes notebook & triggers GPU execution (kernel-metadata.json)
         │
         ▼
[Kaggle GPU Execution (wan_video_generation.ipynb)]
  - Background GPU monitor (nvidia-smi: util %, VRAM, temp, watts)
  - PyTorch CUDA memory tracking (reset peak stats per shot)
  - Wan 2.2 TI2V-5B inference with memory offloading
  - Generates shot_XX.mp4, shot_XX.json, shot_XX_gpu.csv
  - Archives into wan_outputs.zip
         │
         ▼
[pipeline.video.kaggle_workflow status & download]
  - Polls status without consuming GPU
  - Downloads wan_outputs.zip to outputs/kaggle_video_outputs/
         │
         ▼
[pipeline.video.kaggle_workflow import-outputs & report]
  - Ingests MP4s into assets/video/<scene_id>/<shot_id>.mp4
  - ffprobe stream validation (dimensions, duration, fps)
  - Appends audit events to runs.jsonl
  - Displays GPU metrics and energy usage summary
```

## Component Breakdown

1. **Configuration & Credentials (`config/kaggle.yaml`, `.env.example`, `.gitignore`)**:
   - Stores user-customizable Kaggle settings: username, dataset slug, kernel slug, accelerator, timeout, directories.
   - Supports `KAGGLE_API_TOKEN` and `KAGGLE_USERNAME` / `KAGGLE_KEY`.
   - Strict secret sanitization: tokens are never printed or logged.

2. **Kaggle Client Abstraction (`pipeline/video/kaggle_client.py`)**:
   - Thin, robust wrapper around the Kaggle CLI / Python API.
   - Methods: `check_auth()`, `create_or_update_dataset()`, `push_kernel()`, `get_kernel_status()`, `download_kernel_output()`.
   - Automatic token redaction from stdout/stderr.

3. **Workflow Orchestrator (`pipeline/video/kaggle_workflow.py`)**:
   - Unified CLI providing: `validate`, `prepare`, `upload`, `push`, `run`, `status`, `download`, `import-outputs`, `report`.
   - Safety guard: `validate`, `prepare`, `status`, `download` never invoke GPU actions.
   - `run` requires explicit user confirmation / arguments (`--shot-id`).

4. **Enhanced Kaggle Notebook (`notebooks/wan_video_generation.ipynb` via `scripts/build_notebook.py`)**:
   - Comprehensive background GPU utilization sampling (`nvidia-smi` logger thread).
   - PyTorch CUDA peak memory tracking with per-shot reset.
   - Wan 2.2 TI2V-5B image-to-video inference.
   - Standardized per-shot metadata JSON and GPU metrics CSV.
   - Export ZIP matching the specified `wan_outputs/` directory structure.

5. **Testing Suite (`tests/test_kaggle_workflow.py`)**:
   - 100% mocked Kaggle CLI/API tests with zero network calls and zero GPU quota usage.
   - Tests: credentials parsing, token redaction, command assembly, upload logic, status parsing, corrupted video rejection, cache key determinism, error recovery.

6. **Documentation Updates**:
   - `README.md`, `ARCHITECTURE.md`, `EXPERIMENTS.md`, `FAILURES.md`, `COSTS.md`, `DESIGN.md`.
   - New dedicated guides: `KAGGLE_SETUP.md` and `GPU_USAGE.md`.
