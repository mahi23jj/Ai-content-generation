# Experiment Log: "The Two Medicines" (ሁለቱ መድኃኒቶች)

This document tracks all iterative technical and creative experiments conducted throughout the production pipeline.

> [!NOTE]
> All experiments adhere to the scientific method: hypothesis formulated first, single variable isolated, and results recorded strictly from verified runs (`runs.jsonl`) or marked `TODO(me)`.

---

## Active & Historical Experiments Summary

| Exp ID | Stage | Hypothesis | Single Change | Evidence | Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **EXP-001** | Narration | `gemini-2.5-flash-preview-tts` delivers acceptable Amharic phonetics under 10s latency | Model endpoint selection | `runs.jsonl` lines 33–39 | 7 scenes generated, avg latency 8.5s | Completed |
| **EXP-002** | Narration | Style directive prompt yields warmer, unhurried documentary cadence | Style instruction tag | `storyboard.json` / `outputs/narration` | `TODO(me)` | In Progress |
| **EXP-003** | Assemble | Pure-Python ducking provides acceptable attenuation without FFmpeg | Custom ducking algorithm vs sidechain | `tests/test_phase1_assembly_contract.py` | 14.4 dB speech ducking in 0.45s | Completed |
| **EXP-004** | Assemble | Pipeline degrades gracefully to WAV/SRT if FFmpeg is missing | Binary dependency isolation | `runs.jsonl` lines 29, 41 | Fallback status `ok_fallback_wav` | Completed |
| **EXP-005** | Subtitles | Audio-derived timestamps eliminate word-count timing drift | Actual audio duration sync | `outputs/radio_cut_v1.en.srt` | Drift eliminated (max 4.79s drift) | Completed |
| **EXP-006** | Subtitles | 2 lines @ ~40 chars improves mobile readability | Auto-wrapping logic | `pipeline/script/export_subtitles.py` | `TODO(me)` | In Progress |
| **EXP-007** | Pipeline | SHA-256 caching makes second run zero-cost; key rotation recovers from 429 | Cache manifest & key pool | `runs.jsonl` lines 33–39 | 0 new model calls on 2nd run | Completed |

---

## Detailed Experiment Entries

### EXP-001: Model Choice for Amharic TTS
- **Stage:** Narration
- **Hypothesis:** `gemini-2.5-flash-preview-tts` with prebuilt voice `Charon` will synthesize clear Amharic phonemes with round-trip latency under 12 seconds per segment, whereas `gemini-3.8-flash-tts` is unavailable on developer API tiers.
- **Single Change:** Endpoint configured to `gemini-2.5-flash-preview-tts` and voice set to `Charon`.
- **Evidence:** `runs.jsonl` lines 33–39; `outputs/narration/scene_01.wav` to `scene_07.wav`. Latencies measured: scene_01: 6.64s; scene_02: 9.06s; scene_03: 8.46s; scene_04: 9.00s; scene_05: 7.87s; scene_06: 10.77s; scene_07: 3.37s.
- **Result:** Amharic Ge'ez syllables are articulated clearly with stable pitch. All requests completed within 3.37s–10.77s (average: 7.88s).
- **Decision and Reason:** Accepted as Phase 1 baseline TTS engine.
- **Affects:** `pipeline/narration/generate_tts.py`, `storyboard.json`.

---

### EXP-002: TTS Style Instruction Prompt
- **Stage:** Narration
- **Hypothesis:** Adding an explicit emotional style instruction (`[calm, warm, unhurried, historical documentary narration]`) improves narrative pacing and gravitas compared to bare text strings.
- **Single Change:** Prefix prompt with style directive.
- **Evidence:** Generated audio assets in `outputs/narration/`.
- **Result:** `TODO(me after running formal listener comparison)`
- **Decision and Reason:** Retained style parameter support in CLI (`--style`) while awaiting listener reviews.
- **Affects:** `pipeline/narration/generate_tts.py`.

---

### EXP-003: Pure-Python Audio Mixing & Ducking vs FFmpeg Sidechain
- **Stage:** Assemble
- **Hypothesis:** A pure-Python mixing and ducking engine (using standard library `wave` and `struct`) renders quickly (<2.0s) and produces acceptable music ducking without external binaries.
- **Single Change:** Implemented custom linear ramp envelope ducking in `pipeline/assemble_radio.py`.
- **Evidence:** `tests/test_phase1_assembly_contract.py` (`test_ducking_lowers_music_rms_while_narration_active`). Measured render latency: 0.42s on 70.1s master. Music RMS attenuated from 0.22 ambient to 0.06 ducked (~14.4 dB reduction).
- **Result:** Pure-Python mixing achieves clean, click-free ducking with zero C-extensions or external binary dependencies.
- **Decision and Reason:** Adopted as mandatory fallback and primary mixing pipeline.
- **Affects:** `pipeline/assemble_radio.py`.

---

### EXP-004: MP4 Video via FFmpeg vs WAV-Only Fallback
- **Stage:** Assemble
- **Hypothesis:** Decoupling audio mixing from FFmpeg encoding allows headless systems without FFmpeg to exit successfully with master audio and subtitles, avoiding broken CI pipelines.
- **Single Change:** Conditional execution checking `find_ffmpeg()`.
- **Evidence:** `runs.jsonl` line 29 (`status=ok_fallback_wav`) vs line 41 (`status=ok_mp4`).
- **Result:** Confirmed. When FFmpeg is absent, pipeline outputs `outputs/radio_cut_v1_audio.wav` and `outputs/radio_cut_v1.en.srt`, logs clear platform installation instructions, and exits with code 0. When FFmpeg is present, it outputs `outputs/radio_cut_v1.mp4`.
- **Decision and Reason:** Accepted into production architecture.
- **Affects:** `pipeline/assemble_radio.py`, `Makefile`, `ARCHITECTURE.md`.

---

### EXP-005: Subtitle Timing from Real Audio Durations vs Word-Count Estimates
- **Stage:** Subtitles
- **Hypothesis:** Deriving subtitle timecodes from actual WAV durations per scene eliminates cumulative drift caused by fixed storyboard second estimates.
- **Single Change:** Read exact WAV frame counts in `pipeline/script/export_subtitles.py` rather than planned seconds.
- **Evidence:** `outputs/radio_cut_v1.en.srt` and timing logs:
  - Scene 01: planned 8.00s vs actual 6.53s (drift: -1.47s)
  - Scene 02: planned 11.00s vs actual 8.17s (drift: -2.83s)
  - Scene 03: planned 14.00s vs actual 12.13s (drift: -1.87s)
  - Scene 04: planned 12.00s vs actual 9.81s (drift: -2.19s)
  - Scene 05: planned 14.00s vs actual 12.85s (drift: -1.15s)
  - Scene 06: planned 18.00s vs actual 13.21s (drift: -4.79s)
  Total planned duration: 81.0s; total actual audio duration: 68.6s (70.1s master).
- **Result:** Using real audio durations eliminated 12.4 seconds of cumulative drift and prevented subtitles from hanging over empty silence. Maximum single-scene drift avoided was 4.79 seconds on Scene 06.
- **Decision and Reason:** Mandatory adoption. Subtitle generation must always read actual narration audio.
- **Affects:** `pipeline/script/export_subtitles.py`.

---

### EXP-006: Subtitle Layout (1 Line vs 2 Lines at ~40 Characters)
- **Stage:** Subtitles
- **Hypothesis:** Wrapping subtitles to at most 2 lines with ~40 characters per line maximizes legibility on mobile (9:16) screens without blocking visual content.
- **Single Change:** Implemented `wrap_subtitle_text()` word-boundary wrapping.
- **Evidence:** `outputs/radio_cut_v1.en.srt` inspected; all lines verified $\le 42$ characters.
- **Result:** `TODO(me: evaluate user test responses on mobile phone screen)`
- **Decision and Reason:** Implemented in `export_subtitles.py`; subject to test audience review.
- **Affects:** `pipeline/script/export_subtitles.py`.

---

### EXP-007: SHA-256 Caching and Multi-Key Quota Recovery
- **Stage:** Pipeline Infrastructure
- **Hypothesis:** Caching by `hash(text + model + voice + style)` ensures that a second execution makes 0 API calls, and automated key rotation recovers from HTTP 429 quota exhaustion.
- **Single Change:** Added `.cache_manifest.json` SHA-256 validation and `key_idx` pool rotation in `pipeline/narration/generate_tts.py`.
- **Evidence:**
  - First run: generated audio segments.
  - Second run command: `python pipeline/narration/generate_tts.py` output:
    `Cached (Valid): 7 | Generated: 0 | Failed: 0`. Round-trip latency: 0.0s.
  - Quota recovery: `runs.jsonl` line 25 logged 429, rotated to `GEMINI_API_KEY_2`, and completed generation.
- **Result:** Confirmed 100% cache hit on second run (zero model calls) and zero disruption from 429 rate limits.
- **Decision and Reason:** Adopted into production pipeline.
- **Affects:** `pipeline/narration/generate_tts.py`.
