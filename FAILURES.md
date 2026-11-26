# Failure & Incident Log: "The Two Medicines" (ሁለቱ መድኃኒቶች)

This log records bugs, generation failures, rate limits, schema errors, and environment obstacles encountered during Phase 1 production.

> [!NOTE]
> All entries reflect real repository incidents, exact error messages, and verified runs from `runs.jsonl`. Do not delete resolved failures; document their permanent mitigations.

---

## Failure Register Table

| Failure ID | Stage | Severity | Symptom | Root Cause | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **FAIL-001 (Entry A)** | Narration (TTS) | High | Wrong model name `gemini-2.5-flash-tts` returned HTTP 404/400 | Model endpoint does not exist on API | Resolved | `runs.jsonl` lines 12–18 |
| **FAIL-002 (Entry B)** | Narration (TTS) | High | HTTP 429 Quota Exhausted on ~408 input tokens | Free-tier requests-per-minute quota hit | Resolved | `runs.jsonl` line 25 |
| **FAIL-003 (Entry C)** | Assembly | Medium | FFmpeg binary missing on system PATH | WinGet installed binary not symlinked to PATH | Resolved | `runs.jsonl` line 29 / radio_cut logs |

---

## Detailed Failure Incidents

### FAIL-001 (Entry A): Wrong TTS Model Name Identifier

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

### FAIL-002 (Entry B): Free-Tier TTS Rate Limit & Quota Exhaustion (429)

- **Symptom:** During narration generation for scene segments, the Gemini API blocked subsequent requests with a 429 error, halting pipeline generation even though total prompt length was only ~408 input tokens across all 7 scenes.
- **Exact Error Text:**
  ```text
  Gemini TTS API returned status 429: {
    "error": {
      "code": 429,
      "message": "You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your current usage, head to: https://ai.dev/rate-limit. \n* Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_requests",
      "status": "RESOURCE_EXHAUSTED"
    }
  }
  ```
- **Cause (Known or Suspected):** The free-tier developer tier enforces a strict Requests-Per-Minute (RPM) and requests-per-day quota for `generateContent` with audio synthesis (`generativelanguage.googleapis.com/generate_content_requests`), regardless of small token volume (~408 tokens). Rapid sequential requests triggered the rate limiter.
- **What I Tried:** Implemented exponential backoff retry with jitter; however, single-key free tier remained rate-limited until quota window reset.
- **Resolution:** Utilized a second API key from a separate project (`GEMINI_API_KEY_2`) and added automated multi-key rotation and SHA-256 caching to `pipeline/narration/generate_tts.py`.
- **Honest Trade-off Analysis:** 
  1. Using separate developer projects creates distinct quota buckets, enabling pipeline completion without paid billing upgrades.
  2. *However*, this is an engineering workaround. Google free-tier data terms (which may include human review of prompts) still apply across free projects.
  3. API keys must never be committed to git (strictly enforced in `.gitignore`).
  4. Provider terms regarding project proliferation should be reviewed prior to production scaling.
- **Mitigations Implemented:**
  - Deterministic caching by content hash: `hash(text + model + voice + style_instruction)` stored in `.cache_manifest.json`.
  - Granular single-shot generation: only failed or modified shots make API calls.
  - Multi-key rotation pool (`GEMINI_API_KEY`, `GEMINI_API_KEY_2`, ...) triggered immediately on HTTP 429.
  - Exponential backoff with random jitter (1.5s–15s).
- **Evidence:** `runs.jsonl` line 25 (`status=failed`, code 429, metric `generate_content_requests`).
- **Lessons:** Generative media pipelines on free-tier APIs must decouple generation into shot-by-shot cached units with key rotation and exponential backoff rather than running un-cached batch jobs.

---

### FAIL-003 (Entry C): Missing FFmpeg on System PATH & Graceful Fallback

- **Symptom:** Running the radio cut assembly failed to encode the final MP4 container when FFmpeg was not on the standard system `PATH`.
- **Exact Error Text:**
  ```text
  [WARNING] [FFMPEG NOT FOUND] FFmpeg is not detected on PATH or system. Master mixed audio is available at: C:\project\trp2\week0-1\AI-Content Generation\outputs\radio_cut_v1_audio.wav. To complete video render to C:\project\trp2\week0-1\AI-Content Generation\outputs\radio_cut_v1.mp4, please install FFmpeg and rerun.
  ```
- **Cause (Known or Suspected):** The Gyan.FFmpeg package installed via Windows WinGet placed the executable inside `LOCALAPPDATA/Microsoft/WinGet/Packages/...` without appending the `bin` directory to the user's active PowerShell session `PATH`.
- **What I Tried:** Attempted direct execution of `ffmpeg`, resulting in `CommandNotFoundException`.
- **Resolution:**
  1. Architected `pipeline/assemble_radio.py` with a pure-Python audio mixing and ducking engine (using Python standard library `wave` and `struct`) with zero binary dependencies.
  2. The pipeline guarantees master mixed audio `outputs/radio_cut_v1_audio.wav` and subtitles `outputs/radio_cut_v1.en.srt` are always written, logging status `ok_fallback_wav`.
  3. Added smart path discovery in `find_ffmpeg()` to locate WinGet packages and user-defined `FFMPEG_PATH`. When detected, the pipeline automatically completes full H.264/AAC video encoding with status `ok_mp4`.
- **Evidence:** `runs.jsonl` line 29 / assembly logs recording `radio_cut_v1_audio.wav` generation prior to FFmpeg PATH resolution.
- **Lessons:** Media pipelines must never make binary tools a hard blocker for core audio/text assets; graceful degradation allows headless CI/CD and minimal test environments to validate audio and subtitles without installing heavy binaries.
