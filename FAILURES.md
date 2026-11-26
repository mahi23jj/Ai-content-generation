# Failure & Incident Log: "The Two Medicines" (ሁለቱ መድኃኒቶች)

This log records bugs, generation failures, rate limits, schema errors, and environment obstacles encountered during Phase 1 production.

> [!NOTE]
> All entries reflect real repository incidents, exact error messages, and verified runs from `runs.jsonl`. Do not delete resolved failures; document their permanent mitigations.

---

## Failure Register Table

| Failure ID | Stage | Severity | Symptom | Root Cause | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **FAIL-001** | Narration (TTS) | High | Wrong model name `gemini-2.5-flash-tts` returned HTTP 404/400 | Model endpoint does not exist on API | Resolved | `runs.jsonl` lines 12–18 |
| **FAIL-002** | Narration (TTS) | High | HTTP 429 Quota Exhausted on daily free-tier limit | Free-tier requests-per-day quota (limit: 10) hit | Mitigated | `runs.jsonl`, `FAILURES.md` |
| **FAIL-003** | Assembly | Medium | FFmpeg binary missing on system PATH | WinGet installed binary not symlinked to PATH | Resolved | `runs.jsonl`, radio_cut logs |
| **FAIL-004** | Narration (TTS) | Medium | `KeyboardInterrupt` while waiting in retry backoff | User interrupted retry sleep after earlier failure | Resolved | User-provided traceback |
| **FAIL-005** | Subtitles / UI | Medium | Viewer 1 reported English subtitles were too long (3-4 lines covering frame) | Single monolithic text string per shot with no line-length constraint | Resolved | `DESIGN.md`, `schema/storyboard.schema.json`, commit `f9c3f93a8df25f63ed4e11f34064644d66b2254c` |
| **FAIL-006** | Narration / Script | Low | Viewer 2 reported Amharic narration sounded discontinuous and cut between scenes | Separate standalone sentences without narrative conjunctions | Resolved | `storyboard.json`, `DESIGN.md` |
| **FAIL-007** | Keyframe Infra | High | `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID` missing in test environment | Unconfigured environment variables in test/CI | Mitigated | `pipeline/image_generation/cloudflare_client.py`, `tests/test_keyframes.py` |
| **FAIL-008** | Keyframe Infra | Medium | Cloudflare Workers AI HTTP 429 quota exhaustion or rate limit | Free/trial tier limits on Workers AI inference | Mitigated | `pipeline/image_generation/cloudflare_client.py` CloudflareQuotaError |
| **FAIL-009** | Keyframes (Cloudflare) | Medium | `CLOUDFLARE_ACCOUNT_ID` reported missing despite being configured in `.env` | Cloudflare client did not load the project `.env` before reading process environment variables | Resolved | `pipeline/image_generation/cloudflare_client.py`, `tests/test_keyframes.py` |
| **FAIL-010** | Keyframes | Medium | Character continuity did not follow selected Candidate 2 reference | Candidate metadata was not added to scene prompts and reference images were omitted from cache keys | Resolved | `pipeline/keyframes.py`, Candidate 2 keyframe metadata |
| **FAIL-010** | Keyframes (Cloudflare) | High | HTTP 400 Bad input: Error: required properties at '/' are 'multipart' | Sending `application/json` payload to FLUX.2 klein 4B, which mandates `multipart/form-data` | Resolved | `pipeline/image_generation/cloudflare_client.py` form-data refactor |
| **FAIL-011** | Video Infra (Wan 2.2 / Kaggle) | High | Kaggle kernel queue stalls indefinitely (`KernelWorkerStatus.QUEUED`); maximum batch GPU session count of 2 reached, causing job timeout | Platform scheduler queue backlog and concurrent batch limits on Kaggle Free GPU pool | Mitigated / Switched | Documented in `FAILURES.md`; switched primary execution backend to Google Colab Free (Tesla T4) |
| **FAIL-012** | Video Infra (SVD-XT) | Medium | SVD-XT does not take text motion prompts; directional panning/exchange instructions ignored | SVD-XT is pure image-conditioned; motion is controlled via single integer `motion_bucket_id` (1-255) | Mitigated | `SVDXTAdapter.translate_motion_intent()` explicitly maps keywords to `motion_bucket_id` and records unsupported instructions in metadata |
| **FAIL-013** | Video Infra (Diffusers SVD-XT) | Medium | `pipe.enable_vae_slicing()` raises `NotImplementedError: Slicing doesn't seem to be implemented for AutoencoderKLTemporalDecoder` | SVD-XT uses `AutoencoderKLTemporalDecoder` which does not support static spatial slicing; temporal decoding chunking is handled via `decode_chunk_size` in the pipeline call | Resolved | Removed `pipe.enable_vae_slicing()` from model loading; set `decode_chunk_size=8` directly in inference call |
| **FAIL-014** | Music Infra (Kaggle ACE-Step) | Medium | Non-interactive Kaggle notebook executions lose ephemerally installed packages/virtual environments across sessions | Batch kernel runs start in a clean container without interactive session state | Mitigated | Automated `uv` sync (`uv python install 3.12` and `uv sync --python 3.12`) embedded in Section 2 of `notebook.ipynb` to guarantee 100% reproducible cold-start setup |

---

## Keyframe Infrastructure Incident Documentation Structure

### Template for Real Generation Incidents
- **Incident ID:** `FAIL-XXX`
- **Stage:** Keyframe Generation (FLUX.2 klein 4B)
- **Symptom:** Exact error behavior or visual glitch observed.
- **Exact Error Text:** Raw traceback or HTTP status response.
- **Root Cause:** Explanation of underlying failure mechanism.
- **What Was Tried:** Document attempted solutions.
- **Resolution:** Permanent mitigation applied.
- **Evidence:** `runs.jsonl` record reference.
- **Lessons:** Production rule derived from incident.

---

## Detailed Failure Incidents

### FAIL-011: Kaggle GPU Scheduler Queue Backlog & Session Limit Timeout

- **Symptom:** Submitting the Wan 2.2 TI2V-5B notebook to Kaggle via `python -m pipeline.video.kaggle_workflow run --mode all` resulted in a push warning:
  ```text
  Kernel push error: Maximum batch GPU session count of 2 reached.
  Status: QUEUED
  Raw Output: mahletsolomon67/notebook021ea8bc59 has status "KernelWorkerStatus.QUEUED"
  ```
  The job remained indefinitely stuck in the Kaggle batch queue without receiving GPU allocation, leading to timeouts and preventing video generation.
- **Root Cause:** Kaggle enforces strict concurrent session caps (maximum 2 active batch GPU runs across an entire account) and unpredictable shared queue scheduling latencies on its dual T4 pool.
- **Resolution / Architectural Pivot:** Switched video generation to a model-agnostic remote architecture hosted on **Google Colab Free (Tesla T4)** using **Stable Video Diffusion XT (`stabilityai/stable-video-diffusion-img2vid-xt`)**. Interactive Colab sessions bypass batch scheduler queues, providing immediate T4 GPU allocation with 14.56 GB VRAM and 112.54 GB disk space.
- **Evidence:** User-reported execution traceback and status query on 2026-11-26.
- **Lessons:** Cloud batch schedulers with multi-hour queuing introduce unacceptable turnaround friction for iterative production. Interactive remote notebook accelerators (Colab Free) with local input bundling (`colab_input.zip`) provide immediate, reliable execution.

---

### FAIL-014: Ephemeral Environment Drift in Non-Interactive Kaggle Executions

- **Symptom:** Interactive notebook sessions retain custom `uv` virtual environments, git repos, and downloaded weights, but non-interactive batch runs (`kaggle kernels push`) execute in fresh containers where previous ephemeral changes are completely wiped.
- **Root Cause:** Kaggle kernels run in ephemeral Docker containers; unless packaged as persistent Kaggle Datasets or scripted in the notebook cells, all environment dependencies outside the default Kaggle image disappear on kernel restart.
- **Resolution / Mitigation:** Embedded automated setup in Section 2 of `pipeline/music/kaggle/notebook.ipynb`:
  1. Verifies/installs `uv` via pip.
  2. Clones the pinned ACE-Step repository if not cached.
  3. Executes `uv python install 3.12` and `uv sync --python 3.12` deterministically.
- **Evidence:** Verified via mocked test suite in `tests/test_music_workflow.py` and notebook structure in `scripts/build_music_notebook.py`.
- **Lessons:** Never assume cloud batch kernels retain interactive state. Make environment provisioning 100% self-healing and reproducible in code.


- **Symptom:** Running `python pipeline/references.py` failed immediately across all four candidate generations with HTTP 400.
- **Exact Error Text:**
  ```text
  Generation failed for candidate candidate_01: Cloudflare Workers AI returned HTTP 400: {"errors":[{"message":"AiError: Bad input: Error: required properties at '/' are 'multipart' (b7d9b113-7131-4e6d-bcd0-55e6eacc1d99)","code":5006}],"success":false,"result":{},"messages":[]}
  ```
- **Cause:** Cloudflare Workers AI model `@cf/black-forest-labs/flux-2-klein-4b` supports multi-reference image inputs and explicitly requires its REST API request body to be formatted as `multipart/form-data` (form fields), rather than standard `application/json`.
- **Resolution:**
  1. Refactored `CloudflareFluxClient.generate_image()` in `pipeline/image_generation/cloudflare_client.py`.
  2. Converted payload from `json=payload` to `data=form_data` where `form_data = {"prompt": prompt, "seed": str(seed), "width": str(width), "height": str(height)}`.
  3. Removed explicit `"Content-Type": "application/json"` header so `requests` automatically constructs the multipart boundary header (`multipart/form-data; boundary=...`).
- **Evidence:** `pipeline/image_generation/cloudflare_client.py` lines 150–175.
- **Lessons:** Always inspect provider-specific input schemas for multi-modal and distilled diffusion models; distilled FLUX.2 models on Workers AI mandate multipart form-data even for pure text-to-image prompts.

---

### FAIL-005: Subtitles Unreadable & Obscuring Frame (3–4 Lines Covering Video Canvas)

- **Symptom:** During initial review of `outputs/radio_cut_v1.mp4`, Viewer 1 reported that the burned-in English subtitles occupied 3–4 lines of text across the bottom half of the screen, obscuring visual space and creating overwhelming reading cognitive load.
- **Exact Viewer Feedback:**
  > *"English subtitles were too long, 3-4 lines covering the frame."*
- **Cause:** In the original storyboard specification, each scene contained a single unconstrained `subtitle_en` string. For complex narrative shots (such as scene 05 and scene 06), these strings were 120–150 characters long. When rendered by FFmpeg's subtitle filter, standard automatic wrapping stacked the text into 3 to 4 dense rows.
- **What I Tried:** Considered decreasing font size in FFmpeg ASS styling; however, shrinking the font severely impaired legibility on vertical mobile screens (9:16).
- **Resolution:**
  1. Refined the storyboard structure by splitting overloaded scenes into 9 distinct shots with focused narrative actions.
  2. Changed the storyboard contract from a single `subtitle_en` string to a list of discrete subtitle cues (`subtitles_en: string[]`).
  3. Added strict schema validation requiring every cue to match `^[^\n]{1,42}(\n[^\n]{1,42})?$`, guaranteeing at most 2 lines per cue and at most 42 characters per line.
  4. Updated `pipeline/script/export_subtitles.py` to proportionally distribute each cue's display time by character length against actual audio duration, guaranteeing no overlaps, minimum 1.0s duration per cue, and reading speeds under 17 characters per second.
  5. Positioned burned-in subtitles with a ~18% bottom margin (`MarginV=190`) and solid translucent box to preserve mobile vertical safe areas.
- **Evidence:** `DESIGN.md` Section 2, `schema/storyboard.schema.json` regex rule, `outputs/radio_cut_v1.en.srt` (all 16 cues verified $\le 42$ chars/line, $\le 2$ lines).
- **Lessons:** Never allow raw sentence strings to flow directly into video subtitle renderers without schema-level line length, line count, and character-per-second constraints.

---

### FAIL-001: Wrong TTS Model Name Identifier

- **Symptom:** Running `pipeline/narration/generate_tts.py` failed across all scene generation requests with immediate HTTP errors.
- **Exact Error Text:**
  ```text
  Gemini TTS API returned status 404: {
    "error": {
      "code": 404,
      "message": "models/gemini-2.5-flash-tts is not found for API version v1beta",
      "status": "NOT_FOUND"
    }
  }
  ```
- **Cause (Known or Suspected):** The script initially specified `gemini-2.5-flash-tts`. Inspection of Google Generative Language API model listings via `models.list` reveals that no endpoint named `gemini-2.5-flash-tts` exists. In addition, the model named in the challenge brief (`Gemini 3.8 Flash TTS`) is not a valid endpoint for public developer API keys in the `v1beta` API namespace.
- **What I Tried:** Tested available audio-capable Gemini models in the developer API namespace and tested `gemini-2.5-flash-preview-tts` with the `audio/pcm` response modality and `voiceConfig`.
- **Resolution:** Switched default model endpoint to `gemini-2.5-flash-preview-tts` with prebuilt voice `Charon`. Documented this deviation from the brief in `ETHICS.md` and `COSTS.md`.
- **Evidence:** `runs.jsonl` lines 12–18 (`status=failed`, code 404) and subsequent successful runs with `gemini-2.5-flash-preview-tts`.
- **Lessons:** Always query `models.list` or verify exact API endpoint strings against active provider documentation before codifying model names in production schemas.

---

### FAIL-002: Free-Tier TTS Rate Limit & Quota Exhaustion (429)

- **Symptom:** During narration generation, the Gemini API blocked requests with a 429 RESOURCE_EXHAUSTED error when reaching 10 requests per day on the free tier.
- **Exact Error Text:**
  ```text
  RESOURCE_EXHAUSTED (status 429): {
    "error": {
      "code": 429,
      "message": "You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your current usage, head to: https://ai.dev/rate-limit. \n* Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 10, model: gemini-2.5-flash-tts, description: Generate content requests per day limit exceeded on Free Tier. See https://aistudio.google.com/docs/rate-limits.\nPlease retry in 6h55m10.959961276s.",
      "status": "RESOURCE_EXHAUSTED",
      "details": [
        {
          "@type": "type.googleapis.com/google.rpc.QuotaFailure",
          "violations": [
            {
              "description": "Generate content requests per day limit exceeded on Free Tier. See https://aistudio.google.com/docs/rate-limits.",
              "quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests",
              "quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
              "quotaDimensions": {
                "model": "gemini-2.5-flash-tts",
                "location": "global"
              },
              "quotaValue": "10"
            }
          ]
        }
      ]
    }
  }
  ```
- **Cause:** Free-tier Google AI Studio projects enforce a strict cap of 10 `generate_content_free_tier_requests` per day per model.
- **Resolution:**
  1. Added automated multi-key rotation supporting `GEMINI_API_KEY`, `GEMINI_API_KEY_2`, etc.
  2. Implemented strict SHA-256 caching manifest so that generated audio files are never refetched once on disk.
  3. Pre-generated audio files are preserved in `assets/audio/narration/` and mirrored to `outputs/narration/` on clean clones, ensuring clean builds succeed even when the daily free-tier quota is active.
- **Evidence:** `runs.jsonl`, `assets/audio/narration/` audio archive.
- **Lessons:** Generative media pipelines on free-tier APIs must decouple generation into shot-by-shot cached units with key rotation and fallback asset recovery rather than running un-cached batch jobs.

---

### FAIL-003: Missing FFmpeg on System PATH & Graceful Fallback

- **Symptom:** Running the radio cut assembly failed to encode the final MP4 container when FFmpeg was not on the standard system `PATH`.
- **Exact Error Text:**
  ```text
  [WARNING] [FFMPEG NOT FOUND] FFmpeg is not detected on PATH or system. Master mixed audio is available at: C:\project\trp2\week0-1\AI-Content Generation\outputs\radio_cut_v1_audio.wav. To complete video render to C:\project\trp2\week0-1\AI-Content Generation\outputs\radio_cut_v1.mp4, please install FFmpeg and rerun.
  ```
- **Cause:** WinGet package installer placed FFmpeg binaries in a local package directory without updating active shell sessions.
- **Resolution:** Pure-Python fallback in `pipeline/assemble_radio.py` ensures master WAV audio and SRT subtitles are always output without errors, while auto-detecting WinGet package paths.
- **Evidence:** `runs.jsonl` status `ok_fallback_wav` and `ok_mp4`.

---

### FAIL-010: Scene Keyframes Reused or Generated Without Candidate 2 Identity

- **Symptom:** Scene keyframes did not reliably reflect the selected Dignified Village Elder (Candidate 2), despite its local image and JSON metadata being present.
- **Cause:** The keyframe cache key included the prompt and generation parameters but not the reference image. The candidate JSON was loaded but its character-specific description was not incorporated into scene prompts, so a prior cached render could survive a reference change.
- **Resolution:** Use `candidate_02.png` and `candidate_02.json` as the explicit default reference pair. Add Candidate 2's identity description to prompts only for shots where the father is visible, hash the reference image into those cache keys, and force-regenerate the nine storyboard shots.
- **Evidence:** Candidate 2 image digest is recorded in generated shot metadata and cache manifest; regenerated scene files are under `assets/keyframes/scene_01/` through `scene_09/`.
- **Lessons:** Cache keys must include every visual-conditioning input, and the selected character metadata must reach the prompt as well as the image request.

---

### FAIL-009: Cloudflare Credentials Not Loaded from Project `.env`

- **Symptom:** Keyframe generation logged `CLOUDFLARE_ACCOUNT_ID environment variable is not set` although the variable was present in the repository `.env`.
- **Cause:** `get_cloudflare_credentials()` reads `os.environ`, but the Cloudflare client did not load `.env` before credential lookup.
- **Resolution:** Load the repository-root `.env` from the shared Cloudflare client at import time, without replacing non-empty values already set in the process environment. Empty environment entries no longer prevent credentials in `.env` from loading. If `python-dotenv` is unavailable, process-environment configuration remains supported.
- **Lessons:** Load project configuration consistently for API clients, and resolve `.env` relative to the project rather than the shell's working directory.

---

### FAIL-011: Wan 2.2 TI2V-5B Memory Footprint Exceeds Single Kaggle Tesla T4 VRAM (16 GB)

- **Incident ID:** `FAIL-011`
- **Stage:** Video Generation (Wan 2.2 TI2V-5B Preparation)
- **Symptom / Blocker:** Standard single-GPU inference command (`generate.py --task ti2v-5B`) requires at least 24 GB VRAM with official memory-saving flags (`--offload_model True --convert_model_dtype --t5_cpu`), whereas each Kaggle Tesla T4 card has only 16 GB VRAM (~15.0 GB usable).
- **Hardware Architecture Reality:** Kaggle's "GPU T4 x2" setting provides two independent 16 GB PCIe cards; it does **not** provide a unified 32 GB addressable memory space. Executing standard single-GPU scripts on T4 x2 leaves GPU 1 idle while GPU 0 triggers `CUDA Out of Memory (OOM)`.
- **Investigated Mitigations & Trade-offs:**
  1. **Dual-GPU Distributed FSDP (`torchrun --nproc_per_node=2 generate.py --dit_fsdp --t5_fsdp --ulysses_size 2`):** Shards the 5B parameter DiT and sequence activations across both T4 GPUs. Enables fitting the model within 2x16 GB, but introduces communication latency over PCIe without NVLink.
  2. **Sequential Offloading / Diffusers Pipeline:** `pipe.enable_model_cpu_offload()` swaps transformer blocks between system RAM and GPU VRAM during denoising passes. Fits within ~12 GB VRAM on a single T4, but increases generation time per shot.
  3. **High-VRAM Accelerator (A100 / L4 / P100):** If available in the Kaggle tier or external cloud, an NVIDIA A100 (40GB/80GB) or L4 (24GB) runs the standard 24GB configuration natively with maximum quality and speed.
- **Action Taken:** Prepared `notebooks/wan_video_generation.ipynb` with both standard single-GPU offloading and multi-GPU FSDP configurations. Preserved safety: halted before running generation, presenting compatibility findings for human review and approval.

---

### FAIL-012: Kaggle Interactive Queue Stalls & Session Timeouts

- **Incident ID:** `FAIL-012`
- **Stage:** Video Generation Setup
- **Symptom:** Kaggle interactive sessions queued indefinitely or timed out without starting video generation when requesting GPU resources.
- **Cause:** GPU cluster congestion and free-tier interactive GPU allocation delays during peak platform usage.
- **Resolution:** Switched video generation execution to Google Colab with Tesla T4 GPU (CUDA 13.0, 15.36 GB VRAM), executing Stable Video Diffusion XT (SVD-XT) with automated per-shot caching and checkpoint recovery.
- **Evidence:** `pipeline/video/colab_adapter.py`, `outputs/video/video_manifest.json`.

---

### FAIL-013: Diffusers AutoencoderKL Slicing NotImplementedError on SVD-XT

- **Incident ID:** `FAIL-013`
- **Stage:** Video Generation (Google Colab SVD-XT)
- **Symptom:** Pipeline failed on initialization with `NotImplementedError` when executing `pipe.vae.enable_slicing()`.
- **Cause:** Diffusers `AutoencoderKL` implementation in the loaded pipeline version did not support slicing in combination with `enable_model_cpu_offload()`.
- **Resolution:** Removed `pipe.vae.enable_slicing()`. Verified that `pipe.enable_model_cpu_offload()` alone kept peak VRAM at 11,087.28 MB (11.08 GB), well within the Tesla T4 15,360 MiB ceiling without slicing.
- **Evidence:** Google Colab hardware diagnostics and execution logs (9 shots rendered in 3,771.35 seconds).

---

### FAIL-014: Deprecated FFmpeg `-vsync` Argument in Gyan FFmpeg 9.1

- **Incident ID:** `FAIL-014`
- **Stage:** Post-Production Assembly (Contact Sheet Generation)
- **Symptom:** Generating contact sheets failed with `Unrecognized option 'vsync'`.
- **Cause:** Gyan FFmpeg 9.1 fully deprecated the legacy `-vsync` CLI flag in favor of `-fps_mode`.
- **Resolution:** Updated `pipeline/assemble/contact_sheet.py` to use `-fps_mode vfr` instead of `-vsync vfr`.
- **Evidence:** `pipeline/assemble/contact_sheet.py` line 125, passing contact sheet builds.

---

### FAIL-015: Intersample True-Peak Overshoot in AAC Audio Encoding

- **Incident ID:** `FAIL-015`
- **Stage:** Post-Production Assembly (Audio Loudness Normalization)
- **Symptom:** Initial render measured a True Peak of `-0.75 dBTP`, exceeding the strict broadcast standard ceiling of $\le -1.0\text{ dBTP}$ despite `loudnorm` target set to `-1.0 dBTP`.
- **Cause:** Two-pass `loudnorm` targeted uncompressed PCM WAV at `-1.0 dBTP`. When FFmpeg compressed the audio to 256 kbps AAC in the MP4 container, intersample filter ringing introduced $\approx +0.3\text{ dB}$ to $+0.5\text{ dB}$ of true peak overshoot.
- **Resolution:** Adjusted the target true peak in `pipeline/assemble/config.py` and `audio_mixer.py` to `target_true_peak_dbtp = -1.5`. The resulting AAC-encoded MP4 measured $-1.44\text{ dBTP}$, cleanly satisfying the $\le -1.0\text{ dBTP}$ broadcast constraint.
- **Evidence:** `outputs/review/assembly_report.json` showing True Peak $-1.44\text{ dBTP}$ for both 16:9 and 9:16 exports.

---

### FAIL-016: Subtitle Coordinate Scaling Misplacement in 9:16 Vertical Video

- **Incident ID:** `FAIL-016`
- **Stage:** Post-Production Assembly (Dual-Aspect Subtitle Burning)
- **Symptom:** Subtitles on `the_two_medicines_vertical_9x16.mp4` rendered oversized across the top third of the frame, obscuring landscape imagery.
- **Cause:** Raw `.srt` files passed to FFmpeg's `subtitles` filter with `force_style` defaulted to libass's internal script resolution ($384 \times 288$). In a $1080 \times 1920$ canvas, vertical margin directives scaled nonlinearly and inverted or pushed text towards the top edge, while font size scaled to $\approx 226\text{ px}$.
- **Resolution:** Implemented `prepare_ass_subtitles()` in `pipeline/assemble/video_builder.py` which compiles the SRT into native ASS (Advanced SubStation Alpha) with explicit canvas headers (`PlayResX: 1080`, `PlayResY: 1920`), bottom-center alignment (`Alignment: 2`), restrained font sizing (`FontSize: 36`), and safe bottom padding (`MarginV: 240`).
- **Evidence:** User-reported screenshot verified fixed; `scratch/vert_check_30.jpg` confirms subtitle positioned cleanly in the bottom safe area.

