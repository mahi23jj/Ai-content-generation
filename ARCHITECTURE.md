# Technical Architecture & Pipeline Specification

---

## 1. Overview & System Philosophy

"The Two Medicines" pipeline is an automated, reproducible generative-AI short-film production system. It is designed to transform a structured JSON storyboard specification into synchronized, broadcast-ready video files in multiple aspect ratios (16:9 widescreen and 9:16 vertical).

### Core Architectural Principles:
1. **Contract-Driven Generation:** `storyboard.json` is the sole source of truth and contract between all generation stages. No stage makes implicit assumptions outside the storyboard data.
2. **Modularity & Loose Coupling:** Each production stage is an isolated module with strict inputs and outputs.
3. **Idempotence & Granular Caching:** Every asset generation step is cached by content hash and shot ID. Modifying one shot will never trigger regeneration of unaffected shots.
4. **Resilience & Auditability:** Every external model invocation is tracked with execution metadata, latency, cost, and random seeds in `runs.jsonl`.
5. **Phase-Gated Development:** Visual generation (Phase 2) is blocked until the audio/story foundation (Phase 1 Radio Cut) is verified.

---

## 2. Pipeline Stages & Data Flow

```mermaid
flowchart TD
    SB[storyboard.json] --> S1[Stage 1: Validation]
    S1 --> S2[Stage 2: Script & Subtitles]
    S2 --> S3[Stage 3: Narration TTS]
    S2 --> S4[Stage 4: Music Generation]
    S3 & S4 --> S5[Stage 5: Radio Cut Assembly]
    S5 --> RCR[Radio Cut Review & Gate]
    RCR -.->|Approved| S6[Stage 6: Keyframe Image Gen]
    S6 --> S7[Stage 7: Video Shot Gen]
    S7 & S3 & S4 --> S8[Stage 8: Final Film Assembly]
    S8 --> EXP[Stage 9: Multi-Format Export 16:9 & 9:16]
```

### Stage Breakdown

| Stage | Name | Status | Reads | Writes | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Stage 1** | **Storyboard Validation** | **Implemented** | `storyboard.json`, `schema/storyboard.schema.json` | `runs.jsonl`, Console logs | Enforces schema constraints (`reason`, `duration_s`, `seed`, `meta`, `subtitle_en`). |
| **Stage 2** | **Script & Subtitles** | **Implemented** | `storyboard.json` (`subtitle_en`), `outputs/narration/*` | `outputs/radio_cut_v1.en.srt`, `assets/subtitles/*` | Timed English subtitle export with dynamic audio duration synchronization (max 2 lines @ ~40 chars). |
| **Stage 3** | **Narration Generation** | **Implemented** | `storyboard.json` (Amharic `narration` field) | `outputs/narration/*.wav`, `.cache_manifest.json` | Amharic voice synthesis via Gemini TTS API with SHA-256 caching and multi-key rotation on 429 quota. |
| **Stage 4** | **Music Placeholder** | **Implemented** | Custom input or synthetic drone generator | `outputs/temp_synthetic_music.wav` | Ethiopian acoustic pentatonic background bed with automated ducking. |
| **Stage 5** | **Radio Cut Assembly** | **Implemented** | `outputs/narration/*`, `outputs/radio_cut_v1.en.srt` | `outputs/radio_cut_v1_audio.wav`, `outputs/radio_cut_v1.mp4` | Master audio mix and black-screen video rendering with timed subtitles. Degrades to `ok_fallback_wav` if FFmpeg missing. |

---

## 3. Subtitle Data Flow & Fallback Behavior

### Subtitle Data Flow
1. **Source:** English text is read from the per-shot `subtitle_en` field in `storyboard.json`.
2. **Timing Calculation:** Rather than estimating timecodes from word counts, the subtitle engine reads the exact WAV frame count from `outputs/narration/scene_XX.wav`. This eliminates cumulative audio-subtitle drift (up to 4.79 seconds saved).
3. **Line Wrapping:** Lines exceeding 40 characters are split at word boundaries into at most 2 balanced lines for mobile (9:16) viewing.
4. **Validation:** All generated cues are checked for strict monotonic timing, zero overlaps, and non-empty text.

### Audio Assembly & Binary Fallback Architecture
- **Pure-Python Audio Engine:** Audio concatenation, lead-in/lead-out silence, and smooth linear gain ducking (attenuating music by ~14.4 dB during speech) are written in pure Python with zero binary dependencies.
- **Graceful Fallback:** If FFmpeg is absent, `pipeline/assemble_radio.py` outputs `outputs/radio_cut_v1_audio.wav` and `outputs/radio_cut_v1.en.srt`, logs platform install commands, records status `ok_fallback_wav` in `runs.jsonl`, and exits with code 0.
- **FFmpeg Integration:** When FFmpeg is detected, it encodes `outputs/radio_cut_v1.mp4` (H.264 + AAC, black picture) with either burned-in subtitles (via libass) or soft embedded subtitles (via `mov_text`), logging status `ok_mp4`.

---

## 4. Central Logging & Auditability (`pipeline/common.py`)

All model invocations and pipeline stages route through `log_call(stage, model, params, seed, latency_s, cost_usd, status, error=None)`.
- **Secret Protection:** `sanitize_params()` filters all keys matching `key`, `token`, `secret`, `auth`, `password`, or `credential`. No secret or API key is ever logged.
- **Persistent Log:** Records are appended as newline-delimited JSON to `runs.jsonl` at the repository root.
| **Stage 6** | **Keyframe Generation** | Planned | `storyboard.json` (visual prompts) | `assets/keyframes/*.png` | Text-to-image synthesis adhering to 1980s Ethiopian historical aesthetic. |
| **Stage 7** | **Shot Generation** | Planned | `assets/keyframes/*.png`, `storyboard.json` (motion prompts) | `assets/shots/*.mp4` | Image-to-video motion generation for each scene. |
| **Stage 8** | **Film Assembly** | Planned | `assets/shots/*`, `assets/audio/*`, `assets/subtitles/*` | Intermediate composition files | FFmpeg composition, color grading, audio mixing, end-card layout. |
| **Stage 9** | **Export** | Planned | Intermediate compositions | `outputs/film_16x9.mp4`, `outputs/film_9x16.mp4` | Final delivery encoding with audio normalization (-14 LUFS). |

---

## 3. Central Contract: `storyboard.json`

`storyboard.json` sits at the root of the project and dictates:
- Project metadata (title, era, languages, duration, aspect ratios).
- Character design anchors (visual styling, wardrobe, voice profiles).
- Granular shot specifications:
  - `id`: Unique identifier (`shot_01`, `shot_02`, etc.).
  - `duration_seconds`: Shot timing.
  - `visual_prompt`: Base image generation prompt.
  - `motion_prompt`: Video camera trajectory and subject action.
  - `narration`: Amharic text and English translation.
  - `music_cue`: Instrumental and tonal mood.
  - `audio_effects`: Foley sound design.
- Closing title card and ethical disclaimer.

No downstream script parses untyped prompts or invents scene parameters. If an edit is needed, it must be committed to `storyboard.json` and pass validation first.

---

## 4. Caching & Incremental Regeneration Strategy

To prevent unnecessary API costs and ensure rapid iteration:
- Each shot asset is keyed by a cryptographic hash:
  $$\text{AssetKey} = \text{SHA256}(\text{ShotID} + \text{Prompt} + \text{Model} + \text{Parameters} + \text{Seed})$$
- Cache records are maintained in `cache/manifest.json`.
- When pipeline stages run:
  1. The stage calculates the hash for each shot.
  2. If the cached asset exists on disk and the hash matches, the stage skips generation.
  3. If a prompt or parameter changed for `shot_03`, **only `shot_03` is regenerated**. All other shots remain untouched.
  4. Assembly stages re-use untouched shot videos and simply re-mux the final timeline.

---

## 5. Failure Handling & Retry Logic

1. **Transient Network Errors:** Up to 3 exponential backoff retries (e.g. 2s, 4s, 8s) for external API calls (e.g. Gemini API).
2. **Rate Limits / Quotas:** Immediate graceful pause with an error record in `runs.jsonl` and a clear CLI alert before terminating.
3. **Safety / Content Filters:** If a model provider triggers a content flag (e.g. historical medicine misidentification flagged as self-harm/toxicity), the error is logged to `FAILURES.md` and `runs.jsonl`, prompting prompt re-phrasing rather than silent failure.
4. **Validation Failures:** The pipeline halts immediately at Stage 1 if `storyboard.json` does not strictly validate against `schema/storyboard.schema.json`.

---

## 6. Execution Logging Specification (`runs.jsonl`)

All model invocations, generation operations, and batch runs are appended to `runs.jsonl` as newline-delimited JSON objects.

### JSON Lines Record Schema:

```json
{
  "timestamp": "2026-11-25T20:30:00Z",
  "stage": "narration",
  "shot_id": "shot_01",
  "provider": "google",
  "model": "gemini-2.5-flash-preview-tts",
  "operation": "text-to-speech",
  "parameters": {
    "voice_name": "am-ET-Standard-B",
    "speaking_rate": 1.0,
    "pitch": 0.0,
    "audio_encoding": "LINEAR16"
  },
  "seed": 42,
  "latency_seconds": 1.45,
  "status": "success",
  "error": null,
  "cost_usd": 0.00045,
  "output_file": "assets/audio/narration/shot_01.wav"
}
```

### Logging Fields:
- `timestamp`: ISO-8601 UTC timestamp.
- `stage`: Pipeline stage name (`script`, `narration`, `music`, `keyframes`, `shots`, `assemble`).
- `shot_id`: Identifier of the shot being processed (or `global`).
- `provider`: Model vendor (`google`, `elevenlabs`, `replicate`, `local`, etc.).
- `model`: Specific model identifier and version string.
- `operation`: Function performed (`text-to-speech`, `text-to-image`, `image-to-video`, etc.).
- `parameters`: Key-value parameters passed to the model.
- `seed`: Integer random seed if supported/used.
- `latency_seconds`: Round-trip execution time in seconds.
- `status`: Outcome (`success`, `failed`, `cached`, `rate_limited`).
- `error`: Error message or trace snippet if status is not `success`.
- `cost_usd`: Estimated or billed API charge for the transaction.
- `output_file`: Relative path to the written asset.
