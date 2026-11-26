# Technical Architecture & Pipeline Specification

---

## 1. Overview & System Philosophy

"The Two Medicines" pipeline is an automated, reproducible generative-AI short-film production system. It is designed to transform a structured JSON storyboard specification into synchronized, broadcast-ready video files in multiple aspect ratios (16:9 widescreen and 9:16 vertical).

### Core Architectural Principles:
1. **Contract-Driven Generation:** `storyboard.json` is the sole source of truth and contract between all generation stages. No stage makes implicit assumptions outside the storyboard data.
2. **Modularity & Loose Coupling:** Each production stage is an isolated module with strict inputs and outputs.
3. **Idempotence & Granular Caching:** Every asset generation step is cached by SHA-256 content hash and shot ID. Modifying one shot will never trigger regeneration of unaffected shots.
4. **Resilience & Auditability:** Every external model invocation is tracked with execution metadata, latency, cost, and random seeds in `runs.jsonl`.
5. **Phase-Gated Development:** Visual generation (Phase 2) is blocked until the audio/story foundation (Phase 1 Radio Cut) is verified.

---

## 2. Pipeline Stages & Data Flow

```mermaid
flowchart TD
    SB[storyboard.json] --> S1[Stage 1: Validation]
    S1 --> S2[Stage 2: Script & Subtitles]
    S1 --> S3[Stage 3: Narration TTS]
    S1 --> S4[Stage 4: Music Placeholder]
    S3 & S4 --> S5[Stage 5: Radio Cut Assembly]
    S2 --> S5
    S5 --> RCR[Radio Cut Review Gate]
    RCR -.->|Phase 2: Approved| S6[Stage 6: Keyframe Image Gen]
    S6 --> S7[Stage 7: Video Shot Gen]
    S7 & S3 & S4 --> S8[Stage 8: Final Film Assembly]
    S8 --> EXP[Stage 9: Multi-Format Export 16:9 & 9:16]
```

### Stage Breakdown

| Stage | Name | Status | Reads | Writes | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Stage 1** | **Storyboard Validation** | **Implemented** | `storyboard.json`, `schema/storyboard.schema.json` | `runs.jsonl`, Console logs | Enforces schema constraints (`id`, `reason`, `duration_s`, `seed`, `image_prompt`, `motion_prompt`, `narration`, `subtitles_en` pattern `^[^\n]{1,42}(\n[^\n]{1,42})?$`, shot count 8–12). |
| **Stage 2** | **Script & Subtitles** | **Implemented** | `storyboard.json` (`subtitles_en`), `outputs/narration/*` | `outputs/radio_cut_v1.en.srt`, `assets/subtitles/*` | Timed English subtitle export with dynamic audio duration synchronization (max 2 lines @ $\le 42$ chars/line). |
| **Stage 3** | **Narration Generation** | **Implemented** | `storyboard.json` (Amharic `narration` field) | `outputs/narration/*.wav`, `.cache_manifest.json` | Amharic voice synthesis via Gemini TTS API with SHA-256 caching and multi-key rotation on 429 quota. |
| **Stage 4** | **Music Placeholder** | **Implemented** | Custom input or synthetic drone generator | `outputs/temp_synthetic_music.wav` | Ethiopian acoustic pentatonic background bed with automated ducking. |
| **Stage 4b** | **ACE-Step 1.5 Music Generation** | **Implemented (Ready for Run)** | `config/music.yaml`, `config/soundtrack_prompt.txt` | `assets/music/candidates/*`, `assets/music/selected/soundtrack.wav` | 3-candidate soundtrack generation on Kaggle Dual T4 with Ethiopian acoustic instrumentation, validation, and human selection. |
| **Stage 5** | **Radio Cut Assembly** | **Implemented** | `outputs/narration/*`, `outputs/radio_cut_v1.en.srt` | `outputs/radio_cut_v1_audio.wav`, `outputs/radio_cut_v1.mp4` | Master audio mix and black-screen video rendering with timed subtitles. Degrades to `ok_fallback_wav` if FFmpeg missing. |
| **Stage 6** | **Keyframe Infrastructure** | **Implemented (Phase 1 Ready)** | `storyboard.json` (visual prompts, characters, style) | `assets/keyframes/<scene_id>/shot_XX.png`, `.cache_manifest.json` | Cloudflare Workers AI FLUX.2 klein 4B keyframe generation with SHA-256 caching and companion metadata. |
| **Stage 7** | **Kaggle Wan 2.2 Video Generation** | **Implemented (Ready for Run)** | `assets/keyframes/*`, `storyboard.json` | `outputs/kaggle_video_outputs/*`, `assets/video/*` | Automated Kaggle API orchestration for Wan 2.2 TI2V-5B inference on Kaggle GPU instances with `GPUSampler` background telemetry, memory tracking, and local ingestion. |
| **Stage 7b** | **Model-Agnostic Colab Video Generation (SVD-XT)** | **Implemented (Ready for Run)** | `outputs/colab_input.zip`, approved keyframes | `outputs/colab_output.zip`, `assets/video/*` | Model-agnostic video generation architecture executing on Google Colab Free (Tesla T4) using Stable Video Diffusion XT with CPU offload and chunked VAE decoding. |
| **Audience Validation** | Near-Final Review (Test 3) | **Tool Implemented / Participation Pending** | Near-final cut and consent-safe review template | `audience_reviews.json`, `DESIGN.md`, `REFLECTION.md` | Requires exactly three target-audience participants and validates quote consent, formats, reactions, and storyboard changes. |

---

## 3. Keyframe Generation Architecture (Cloudflare Workers AI FLUX.2 klein 4B)

### Responsibilities
1. **Cloudflare Client (`pipeline/image_generation/cloudflare_client.py`):**
   - Connects to Cloudflare Workers AI endpoint: `https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/black-forest-labs/flux-2-klein-4b`.
   - Reads `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` securely from environment variables.
   - Handles network timeouts, HTTP 401/403 authorization failures, and HTTP 429 quota exhaustion.
   - Validates response image bytes for integrity and dimensions.

2. **Prompt Builder (`pipeline/image_generation/prompt_builder.py`):**
   - Implements strict ordering: $\text{final\_prompt} = \text{style\_block} + \text{character\_description} + \text{image\_prompt}$.
   - Dynamically selects only characters listed in `characters_visible` for the current shot, preventing repeated descriptions.
   - Appends center-weighted composition guidelines ensuring compatibility with 16:9 widescreen and 9:16 vertical crops.
   - Enforces no text/typography in generated visuals.

3. **Orchestrator & Deterministic Cache (`pipeline/keyframes.py`):**
   - Computes canonical SHA-256 hash: $\text{SHA256}(\text{canonical\_json}(\{\text{model}, \text{params}, \text{prompt}, \text{seed}\}))$.
   - For father-visible shots, the cache payload also includes the selected reference image SHA-256. Changing `candidate_02.png` invalidates stale renders rather than reusing an old image.
   - Verifies existing valid images in `assets/keyframes/<scene_id>/shot_XX.png` and skips unnecessary API invocations.
   - Logs generation metadata to `runs.jsonl` via `log_call()`.

---

## 4. Subtitle Data Flow & Fallback Behavior

### Subtitle Data Flow
1. **Source:** English subtitle cues are read from the per-shot `subtitles_en` array in `storyboard.json`.
2. **Timing Calculation:** Rather than estimating timecodes from word counts, the subtitle engine reads the exact WAV frame count from `outputs/narration/scene_XX.wav`. If a shot has multiple cues, the scene's actual duration is split proportionally by character count across cues. This eliminates cumulative audio-subtitle drift.
3. **Line Constraints:** Every cue conforms strictly to `^[^\n]{1,42}(\n[^\n]{1,42})?$`, guaranteeing at most 2 lines and at most 42 characters per line for mobile (9:16) and widescreen legibility.
4. **Validation:** All generated cues are checked for strict monotonic timing, zero overlaps, minimum 1.0s duration, and reading speeds under 17 characters per second.

### Audio Assembly & Binary Fallback Architecture
- **Pure-Python Audio Engine:** Audio concatenation, lead-in/lead-out silence, and smooth linear gain ducking (attenuating music by ~14.4 dB during speech) are written in pure Python with zero binary dependencies.
- **Graceful Fallback:** If FFmpeg is absent, `pipeline/assemble_radio.py` outputs `outputs/radio_cut_v1_audio.wav` and `outputs/radio_cut_v1.en.srt`, logs platform install commands, records status `ok_fallback_wav` in `runs.jsonl`, and exits with code 0.
- **FFmpeg Integration:** When FFmpeg is detected, it encodes `outputs/radio_cut_v1.mp4` (H.264 + AAC, black picture) with burned-in subtitles inside the vertical safe area (bottom margin ~18%), logging status `ok_mp4`.

---

## 5. Video Generation Architecture (Kaggle Cloud vs. Local Integration)

The image-to-video stage decouples resource-intensive GPU model execution from local repository orchestration.

```mermaid
flowchart LR
    subgraph Local Repository
        SB[storyboard.json] --> EXP[pipeline/export_kaggle_bundle.py]
        KF[assets/keyframes/*.png] --> EXP
        EXP --> ZIP[outputs/kaggle_keyframes_bundle.zip]
    end

    subgraph Kaggle Cloud GPU
        ZIP -->|User Uploads as Dataset| KIN[/kaggle/input/keyframes/]
        NB[notebooks/wan_video_generation.ipynb] --> KIN
        NB --> WAN[Wan 2.2 TI2V-5B Model]
        WAN --> KOUT[/kaggle/working/outputs/the_two_medicines_videos.zip]
    end

    subgraph Local Ingestion & Assembly
        KOUT -->|User Downloads| IMP[pipeline/video_import.py]
        IMP --> VDIR[assets/video/scene_XX/shot_XX.mp4]
        IMP --> RLOG[runs.jsonl]
        VDIR --> ASS[Stage 8: Final Film Assembly]
    end
```

### Separation of Responsibilities

| Dimension | Local Repository | Kaggle Notebook Cloud |
| :--- | :--- | :--- |
| **Compute Profile** | Lightweight CPU / Dev environment | Dual GPU (T4 x2) or High-VRAM Accelerator |
| **Storage / Weights** | Zero heavy weights stored (Git stays lean) | Models downloaded to ephemeral `/kaggle/working/models/` |
| **Source of Truth** | `storyboard.json` and `assets/keyframes/` | Read-only input dataset mounted under `/kaggle/input/` |
| **Execution Control** | Automated validation, import, FFmpeg assembly | Manual interactive execution cell-by-cell |
| **Auditability** | Central `runs.jsonl` tracks video imports | Ephemeral session logs and `video_manifest.json` |
| **Caching Contract** | $\text{SHA256}(\text{keyframe\_hash} + \text{motion\_prompt} + \text{model} + \text{seed} + \text{params})$ | Skips existing outputs in `/kaggle/working/outputs/` unless forced |

---

## 6. Central Logging & Auditability (`pipeline/common.py`)

All model invocations and pipeline stages route through `log_call(stage, model, params, seed, latency_s, cost_usd, status, error=None)`.
- **Secret Protection:** `sanitize_params()` filters all keys matching `key`, `token`, `secret`, `auth`, `password`, or `credential`. No secret or API key is ever logged.
- **Persistent Log:** Records are appended as newline-delimited JSON to `runs.jsonl` at the repository root.

---

## 7. Soundtrack & Music Generation Architecture (ACE-Step 1.5 on Kaggle GPU)

```mermaid
flowchart LR
    A[config/soundtrack_prompt.txt] --> B[pipeline.music.prompt_builder]
    B --> C1[Candidate 01: Traditional Strings]
    B --> C2[Candidate 02: Balanced Cinematic]
    B --> C3[Candidate 03: Atmospheric Drone]
    C1 & C2 & C3 --> D[pipeline.music.manifest]
    D --> E[Kaggle Notebook mahletsolomon67/notebook2f6d781851]
    E -->|Dual T4 GPU| F[music_results.zip]
    F --> G[pipeline.music.import_results]
    G --> H[Audio Validation RIFF/44.1kHz/81s]
    H --> I[Human Selection: pipeline.music.select]
    I --> J[assets/music/selected/soundtrack.wav]
    J --> K[FFmpeg Assembly with Speech Ducking -14dB]
```

### Module Responsibilities:
1. **Config & Environment (`pipeline/music/config.py`):** Loads `config/music.yaml`, parses `.env` secrets safely, validates credentials without leaks.
2. **Prompt Builder (`pipeline/music/prompt_builder.py`):** Combines the base Ethiopian historical score brief with 3 curated stylistic variations and pinned seeds (71001, 71002, 71003).
3. **Deterministic Cache (`pipeline/music/cache.py`):** Computes canonical SHA-256 cache keys over prompt, seed, model, version, duration, and parameters.
4. **Audio Validator (`pipeline/music/validate_audio.py`):** Verifies uncompressed WAV headers, channel count, sample rate (44.1 kHz), duration tolerance ($81\text{s} \pm 10\text{s}$), and file integrity.
5. **Kaggle Client (`pipeline/music/kaggle_client.py`):** Wraps Kaggle CLI with automatic credential masking, pull/push/status/logs/download operations, and dependency-injected runner support.
6. **Result Importer (`pipeline/music/import_results.py`):** Unpacks Kaggle distribution archive, validates all candidate streams, extracts companion metadata, and stages to `assets/music/candidates/`.
7. **Candidate Selector (`pipeline/music/select_candidate.py`):** Provides CLI comparison and locks human-curated choice to `assets/music/selected/soundtrack.wav` with selection audit trails.
8. **Final Assembly Ducking:** Selected soundtrack is attenuated under speech via existing pure-Python/FFmpeg sidechain ducking filter (`-14.4 dB` during narration speech).

---

## 8. Final Video Assembly, Dual-Aspect Rendering & Subtitle Engine (`pipeline/assemble/`)

```mermaid
flowchart TD
    A[storyboard.json] --> B[pipeline.assemble.timeline]
    C[assets/video/ SVD-XT clips] --> D[pipeline.assemble.video_builder]
    E[assets/audio/narration/*.mp3] --> F[pipeline.assemble.audio_mixer]
    G[assets/music/selected/soundtrack.wav] --> F
    H[subtitles/the_two_medicines_en.srt] --> I[prepare_ass_subtitles]
    
    F -->|Sidechain Duck -14.4dB + Two-Pass Loudnorm| J[final_audio_mix.wav: -15.14 LUFS, -1.44 dBTP]
    B --> D
    
    D -->|Horizontal 16:9 1920x1080 Lanczos| K[raw_video_concat_horizontal.mp4]
    D -->|Vertical 9:16 Smart Crop / Blurred Extension| L[raw_video_concat_vertical.mp4]
    
    I -->|ASS PlayRes 1920x1080, MarginV 60| M[subtitles_horizontal.ass]
    I -->|ASS PlayRes 1080x1920, MarginV 240| N[subtitles_vertical.ass]
    
    K & J & M --> O[outputs/final/the_two_medicines_horizontal_16x9.mp4]
    L & J & N --> P[outputs/final/the_two_medicines_vertical_9x16.mp4]
    
    O & P --> Q[pipeline.assemble.validator & contact_sheet]
    Q --> R[outputs/review/assembly_report.json]
    Q --> S[outputs/review/*_contact_sheet.jpg]
```

### Sub-Module Responsibilities:
1. **Config Resolver (`config.py`):** Automatically locates Gyan FFmpeg 9.1 binaries via WinGet, establishes export standards (H.264 CRF 17, AAC 256k, 24 fps, -14 LUFS target).
2. **Timeline Engine (`timeline.py`):** Authoritative storyboard-driven timeline mapping shots 01-09 + end card (88.88s duration), calculating per-shot dialogue and pause timings.
3. **Audio Mixer (`audio_mixer.py`):** Concatenates speech with 400ms pauses, mixes music with 14.4 dB ducking during dialogue, applies two-pass EBU R128 `loudnorm` targeting -1.5 dBTP (resulting in measured -1.44 dBTP in AAC).
4. **End Card Generator (`end_card.py`):** Programmatically creates a 3.0s closing title card in Amharic and English with adult literacy promotion context and transparent AI generation disclosures.
5. **Video Builder & Subtitle Engine (`video_builder.py`):**
   - Applies `tpad=stop_mode=clone` to preserve authentic motion speed while extending shot durations to match speech.
   - Dual-aspect framing: smart-crops centered subjects for narrative clarity; applies blurred background extension for wide dual-subject shots (Shots 05 & 07).
   - Generates canvas-aware ASS subtitles with bottom-safe positioning (`MarginV=240` in 9:16, `MarginV=60` in 16:9).
6. **Validator & Review Contact Sheets (`validator.py`, `contact_sheet.py`):** Runs automated FFprobe stream analysis, EBU R128 audio measurements, and extracts 10-frame visual contact sheets for human review.

