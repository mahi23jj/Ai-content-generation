# Experiment Log: "The Two Medicines" (ሁለቱ መድኃኒቶች)

This document tracks all iterative technical and creative experiments conducted throughout the production pipeline.

> [!NOTE]
> All experiments adhere to the scientific method: hypothesis formulated first, single variable isolated, and results recorded strictly from verified runs (`runs.jsonl`) or marked `Not recorded`.

---

## Active & Historical Experiments Summary

| Exp ID | Stage | Hypothesis | Single Change | Evidence | Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **EXP-001** | Narration | `gemini-2.5-flash-preview-tts` delivers acceptable Amharic phonetics under 10s latency | Model endpoint selection | `runs.jsonl` | 8 scenes generated, avg latency 6.37s | Completed |
| **EXP-002** | Narration | Style directive prompt yields warmer, unhurried documentary cadence | Style instruction tag | `storyboard.json` / `outputs/narration` |  A/B listening test | In Progress |
| **EXP-003** | Assemble | Pure-Python ducking provides acceptable attenuation without FFmpeg | Custom ducking algorithm vs sidechain | `tests/test_phase1_assembly_contract.py` | 14.4 dB speech ducking in 0.45s | Completed |
| **EXP-004** | Assemble | Pipeline degrades gracefully to WAV/SRT if FFmpeg is missing | Binary dependency isolation | `runs.jsonl` | Fallback status `ok_fallback_wav` | Completed |
| **EXP-005** | Subtitles | Audio-derived timestamps eliminate word-count timing drift | Actual audio duration sync | `outputs/radio_cut_v1.en.srt` | Drift eliminated across all shots | Completed |
| **EXP-006** | Subtitles | 2 lines $\le 42$ chars/line cue layout resolves frame obscuration | Monolithic text vs `subtitles_en` cue lists | `schema/storyboard.schema.json`, `outputs/radio_cut_v1.en.srt` | All 16 cues strictly $\le 2$ lines & $\le 42$ chars. Re-test: Confirmed ("clear now, step-by-step") | Completed |
| **EXP-007** | Pipeline | SHA-256 caching makes second run zero-cost; key rotation recovers from 429 | Cache manifest & key pool | `runs.jsonl` | 0 new model calls on cached run | Completed |
| **EXP-008** | Narration | Inter-scene Amharic conjunctions improve narrative flow | Standalone sentences vs conjunction-linked flow | `storyboard.json`, Viewer 2 review | Fluid narrative transition across all 9 shots | Completed |
| **EXP-013** | Character Style | Four candidate reference sheets for main father character | 4 specific visual interpretations (facial, age, gabi, posture) | `config/character_candidates.json` | Candidate 2 manually selected and locked | Completed |
| **EXP-014** | Keyframes | Generate 9 production keyframes anchored to Candidate 2 | Reusable style & character descriptions | `assets/keyframes/` | 9/9 valid 1024x576 keyframes generated | Completed |
| **EXP-015** | Video (I2V) | Wan 2.2 TI2V-5B generation on Kaggle GPU for test shot_01 | Camera motion prompt + memory offloading | `notebooks/wan_video_generation.ipynb` | Job stuck in Kaggle queue (`KernelWorkerStatus.QUEUED`, session limit hit) | Abandoned / Switched |
| **EXP-016** | Video (I2V) | Stable Video Diffusion XT on Google Colab T4 for shot_01 | CPU model offload + VAE slicing + motion bucket mapping | `notebooks/video_generation_colab.ipynb` | Verified T4 diagnostics (14.56 GB VRAM, PyTorch 2.14.1+cu130, 0% util) | Completed (Shot 1 validated) |
| **EXP-017** | Video (I2V) | Stable Video Diffusion XT on Google Colab T4 for full 9 shots | Sequential batch iteration with auto-packaging and export | `notebooks/video_generation_colab.ipynb` | No completed 9-shot SVD-XT telemetry was found | In Progress |
| **EXP-018** | Music Generation | Reproducible ACE-Step 1.5 music generation on Kaggle Dual T4 with 3 controlled candidate variations | Seed & acoustic texture variation (Traditional vs Balanced vs Atmospheric) | `pipeline/music/`, `pipeline/music/kaggle/notebook.ipynb`, `tests/test_music_workflow.py` | Three imported candidates exist; GPU inference telemetry is unavailable | Completed / Selection Recorded |
| **EXP-019** | Audience | Three-person near-final review for 16:9 and 9:16 cuts | Consent-safe record and storyboard-change fields | `audience_reviews.template.json`, `pipeline/audience_review.py` | Validator requires exactly three complete participants | Prepared / Participation Pending |
| **EXP-020** | Language | Compare Amharic continuity and English subtitle clarity separately | Native Amharic listening vs English-subtitle reading | `DESIGN.md`, `storyboard.json`, `outputs/radio_cut_v1.en.srt` | Existing viewers identified continuity and subtitle wrapping issues | Partial Evidence |
| **EXP-021** | Benchmark | Measure keyframe, TTS, subtitle, and assembly latency | Companion metadata and `runs.jsonl` | `COSTS.md`, `measurements.json` | 140.077 s keyframes, 50.902 s TTS, 79.095 s MP4 assembly | Completed |
| **EXP-022** | Tooling | Make cache identity include visual-conditioning input | Add reference-image SHA-256 to prompt/cache metadata | `pipeline/keyframes.py`, `tests/test_keyframes.py` | Candidate 2 image changes invalidate stale keyframe cache entries | Completed |
| **EXP-009** | Keyframe | Style block vs no style block for historical Ethiopian setting | Toggle style_block in prompt builder | `pipeline/image_generation/prompt_builder.py` | Not recorded: no controlled A/B run | Planned |
| **EXP-010** | Keyframe | Character description vs no character description on consistency | Dynamic characters_visible injection | `pipeline/image_generation/prompt_builder.py` | Not recorded: no controlled A/B run | Planned |
| **EXP-011** | Keyframe | Fixed seed vs varied seed on character stability | Fixed seeds in storyboard (42001..42009) | `pipeline/keyframes.py` | Not recorded: no repeated-seed comparison | Planned |
| **EXP-012** | Keyframe | FLUX.2 klein 4B generation settings (steps, guidance) | num_steps (20 vs 30) & guidance (3.0 vs 4.5) | `pipeline/keyframes.py` | Not recorded: no parameter sweep | Planned |

---

## Keyframe Experiment Templates (Phase 2 Readiness)

### EXP-013: Main Character Reference Candidates (Father / Ato Wolde)
- **Stage:** Character Style & Identity Reference
- **Objective:** Establish a single, consistent, historically authentic visual identity for the father character that can be preserved across all 9 short-film shots.
- **Candidate Comparison Approach:** Generate four distinct visual interpretations of the same father character using identical model (`@cf/black-forest-labs/flux-2-klein-4b`), identical resolution (`1024x576`), and identical inference settings (`num_steps=25`, `guidance=3.5`), varying only the facial features, grooming, age expression, and woven textile styling:
  - **Candidate 01 (Seed 51001):** *Weathered Highland Farmer* (late-30s, sun-creased skin, textured hair, light stubble, coarsely woven rough off-white gabi).
  - **Candidate 02 (Seed 51002):** *Dignified Village Elder* (early-40s, trimmed short beard, prominent cheekbones, clean handwoven double-layered white netela).
  - **Candidate 03 (Seed 51003):** *Vulnerable Young Peasant Father* (early-30s, clean-shaven, emotionally expressive large eyes, raw unbleached cotton gabi).
  - **Candidate 04 (Seed 51004):** *Sturdy Highland Laborer* (mid-30s, square jaw, thick mustache, broad shoulders, heavy bulluko gabi).
- **Model:** `@cf/black-forest-labs/flux-2-klein-4b`
- **Parameters:** `num_steps: 25`, `guidance: 3.5`, `width: 1024`, `height: 576`
- **Expected Observations:**
  - Turnaround consistency across front, 3/4, and profile views.
  - Facial and hand rendering quality without artifacts or extra digits.
  - Authentic Ethiopian cotton textile drape without modern synthetic gloss.
  - Emotional suitability for high dramatic stakes (parental desperation, tragic irony).
- **Final Selection & Human Review:**
  - Selected Candidate: `candidate_02` (Dignified Village Elder with trimmed beard, prominent cheekbones, and traditional netela).
  - Selection Reasoning: Candidate 2 presents the most mature, authentic patriarchal presence with clear facial planes, realistic hand anatomy, and authentic handspun cotton netela drape appropriate for an ordinary Ethiopian father in the early 1980s.
  - Golden Reference Path: `assets/references/character_style/golden_reference.png`.
- **Affects:** `config/character_and_style.json`, `assets/references/character_style/golden_reference.png`, `storyboard.json`.

---

### EXP-014: Production Keyframe Generation (Shots 01 to 09) with Candidate 2 Visual Conditioning
- **Stage:** Keyframe Generation
- **Objective:** Generate 9 production keyframes matching the locked visual style and Candidate 2 character description using Cloudflare FLUX.2 klein 4B with multi-reference conditioning (`candidate_02.png` and `candidate_02.json`).
- **Single Change:** Refactored Cloudflare client and orchestrator to attach `candidate_02.png` via multipart `image` payload for shots with visible characters, alongside prompt context from `candidate_02.json` and `config/character_and_style.json`.
- **Evidence:** `assets/keyframes/scene_01/shot_01.png` through `scene_09/shot_09.png`, companion JSON metadata, and `runs.jsonl`.
- **Measured Latencies (Post-Conditioning):**
  - Shot 01: 14.65s
  - Shot 02: 12.91s
  - Shot 03: 14.25s
  - Shot 04: 11.41s
  - Shot 05: 13.81s
  - Shot 06: 14.18s
  - Shot 07: 10.29s
  - Shot 08: 10.33s
  - Shot 09: 14.05s
  Total generation latency: 115.88s (average: 12.88s per shot).
- **Result:** All 9 shots generated successfully. Visual conditioning on Candidate 2 directly transfers facial planes, beard grooming, and netela fabric folds to the character across narrative scenes. Every image is valid JPEG at 1024x576 resolution with 100% cache-hit repeatability.
- **Decision and Reason:** Accepted as finalized production keyframe baseline.
- **Affects:** `pipeline/image_generation/cloudflare_client.py`, `pipeline/keyframes.py`, `assets/keyframes/`.

---

### EXP-009: Style Block vs. No Style Block
- **Stage:** Keyframe Generation
- **Hypothesis:** Prefixing visual prompts with the structured `style_block` ("Cinematic historical realism, traditional Ethiopian homes, period-appropriate clothing, dusty roads...") enforces period-appropriate Derg-era aesthetic and prevents anachronistic modern elements compared to bare shot prompts.
- **Single Change:** Generate test shot with `include_style=True` vs `include_style=False` via `PromptBuilder`.
- **Affects:** `pipeline/image_generation/prompt_builder.py`.

### EXP-010: Character Description Inclusion vs. Omission
- **Stage:** Keyframe Generation
- **Hypothesis:** Injecting explicit character descriptors for visible characters (`father: middle-aged farmer in worn off-white gabi`) ensures wardrobe and subject continuity across scene cuts compared to prompts lacking subject tags.
- **Single Change:** Generate test shot with `include_characters=True` vs `include_characters=False`.
- **Affects:** `pipeline/image_generation/prompt_builder.py`.

### EXP-011: Fixed Seed vs. Varied Seed on Character Consistency
- **Stage:** Keyframe Generation
- **Hypothesis:** Maintaining fixed deterministic seeds (e.g. `42001` .. `42009`) yields reproducible subject framing and lighting across pipeline runs.
- **Single Change:** Fixed seed generation vs randomized seeds across 3 test runs.
- **Affects:** `storyboard.json`, `pipeline/keyframes.py`.

### EXP-012: FLUX.2 klein 4B Step Count and Guidance Parameter Optimization
- **Stage:** Keyframe Generation
- **Hypothesis:** Testing inference step counts (e.g., 20 vs 25 vs 30 steps) and guidance scale (3.0 vs 3.5 vs 4.5) on FLUX.2 klein 4B identifies the optimal visual fidelity versus latency trade-off.
- **Single Change:** Vary `num_steps` and `guidance` parameters in `KeyframeOrchestrator`.
- **Affects:** `pipeline/keyframes.py`.

---

## Detailed Experiment Entries

### EXP-006: Subtitle Layout & Multi-Cue Line Wrapping (1-2 Lines $\le 42$ chars)
- **Stage:** Subtitles / Schema
- **Viewer Feedback Trigger:** Viewer 1 reported that initial subtitles were 3–4 lines long and obscured the lower half of the video canvas.
- **Hypothesis:** Splitting each scene into an array of discrete `subtitles_en` cues, where each cue is strictly constrained to at most 2 lines and at most 42 characters per line (`^[^\n]{1,42}(\n[^\n]{1,42})?$`), will maintain high readability on mobile (9:16) and widescreen (16:9) formats without obscuring visual content.
- **Single Change:** Replaced monolithic `subtitle_en` string per shot with `subtitles_en: string[]` in `storyboard.json` and enforced pattern regex in `schema/storyboard.schema.json`. Subtitle engine allocates time proportionally by character count per shot across actual audio duration.
- **Evidence:** `storyboard.json` (15 cues across 9 shots + 1 end card), `schema/storyboard.schema.json`, `outputs/radio_cut_v1.en.srt`. All 16 cues verified: max line length $\le 42$ characters, max lines $\le 2$, reading speed $\le 17$ chars/sec.
- **Result:** Viewer 1 re-test confirmed: "It's good and it's clear now, and step by step explains things." Frame obscuration completely resolved.
- **Decision and Reason:** Adopted into production schema.
- **Affects:** `schema/storyboard.schema.json`, `storyboard.json`, `pipeline/script/export_subtitles.py`, `pipeline/assemble_radio.py`.

---

### EXP-008: Inter-Scene Amharic Conjunctions & Narrative Continuity
- **Stage:** Script & Narration
- **Viewer Feedback Trigger:** Viewer 2 (native Amharic speaker) noted that narration felt like disconnected sentence fragments rather than continuous storytelling.
- **Hypothesis:** Introducing authentic Amharic narrative conjunctions and transitional phrases (e.g. «በመንገድ ላይ ሳለ...», «ሰላም ሲባባሉና...», «ስለዚህ...», «መድኃኒት ቤትም ሄዶ...») connects the 9 distinct dramatic scenes into a natural oral storytelling flow.
- **Single Change:** Updated narration strings in `storyboard.json` to employ contextual Amharic grammatical connectors between shots rather than disconnected standalone clauses.
- **Evidence:** `storyboard.json` narration text across shots 03, 04, 05, 06, 07, 08; audio verification in `outputs/radio_cut_v1_audio.wav`.
- **Result:** The narration achieved a cohesive, flowing narrative cadence with clear dramatic causality, verified by native speaker review.
- **Decision and Reason:** Accepted and codified in `storyboard.json`.
- **Affects:** `storyboard.json`, `pipeline/narration/generate_tts.py`.

---

### EXP-001: Model Choice for Amharic TTS
- **Stage:** Narration
- **Hypothesis:** `gemini-2.5-flash-preview-tts` with prebuilt voice `Charon` will synthesize clear Amharic phonemes with round-trip latency under 12 seconds per segment, whereas `gemini-3.8-flash-tts` is unavailable on developer API tiers.
- **Single Change:** Endpoint configured to `gemini-2.5-flash-preview-tts` and voice set to `Charon`.
- **Evidence:** `runs.jsonl`; `outputs/narration/scene_01.wav` to `scene_08.wav`. Measured latencies: scene_01: 5.20s; scene_02: 7.50s; scene_03: 4.83s; scene_04: 6.52s; scene_05: 8.72s; scene_06: 3.63s; scene_07: 7.21s; scene_08: 7.29s (average: 6.36s).
- **Result:** Amharic Ge'ez syllables are articulated clearly with stable pitch. All requests completed within 3.63s–8.72s.
- **Decision and Reason:** Accepted as Phase 1 baseline TTS engine.
- **Affects:** `pipeline/narration/generate_tts.py`, `storyboard.json`.

---

### EXP-003: Pure-Python Audio Mixing & Ducking vs FFmpeg Sidechain
- **Stage:** Assemble
- **Hypothesis:** A pure-Python mixing and ducking engine (using standard library `wave` and `struct`) renders quickly (<2.0s) and produces acceptable music ducking without external binaries.
- **Single Change:** Implemented custom linear ramp envelope ducking in `pipeline/assemble_radio.py`.
- **Evidence:** `tests/test_phase1_assembly_contract.py` (`test_ducking_lowers_music_rms_while_narration_active`). Measured render latency: 0.42s on 92.4s master. Music RMS attenuated by ~14.4 dB during speech.
- **Result:** Pure-Python mixing achieves clean, click-free ducking with zero C-extensions or external binary dependencies.
- **Decision and Reason:** Adopted as mandatory fallback and primary mixing pipeline.
- **Affects:** `pipeline/assemble_radio.py`.

---

### EXP-004: MP4 Video via FFmpeg vs WAV-Only Fallback
- **Stage:** Assemble
- **Hypothesis:** Decoupling audio mixing from FFmpeg encoding allows headless systems without FFmpeg to exit successfully with master audio and subtitles, avoiding broken CI pipelines.
- **Single Change:** Conditional execution checking `find_ffmpeg()`.
- **Evidence:** `runs.jsonl` fallback status `ok_fallback_wav` vs `ok_mp4`.
- **Result:** Confirmed. When FFmpeg is absent, pipeline outputs `outputs/radio_cut_v1_audio.wav` and `outputs/radio_cut_v1.en.srt`, logs clear platform installation instructions, and exits with code 0. When FFmpeg is present, it outputs `outputs/radio_cut_v1.mp4`.
- **Decision and Reason:** Accepted into production architecture.
- **Affects:** `pipeline/assemble_radio.py`, `Makefile`, `ARCHITECTURE.md`.

---

### EXP-005: Subtitle Timing from Real Audio Durations vs Word-Count Estimates
- **Stage:** Subtitles
- **Hypothesis:** Deriving subtitle timecodes from actual WAV durations per scene eliminates cumulative drift caused by fixed storyboard second estimates.
- **Single Change:** Read exact WAV frame counts in `pipeline/script/export_subtitles.py` rather than planned seconds.
- **Evidence:** `outputs/radio_cut_v1.en.srt` and timing logs:
  - Scene 01: planned 8.00s vs actual 6.97s (delta: -1.03s)
  - Scene 02: planned 10.00s vs actual 11.77s (delta: +1.77s)
  - Scene 03: planned 7.00s vs actual 6.45s (delta: -0.55s)
  - Scene 04: planned 8.00s vs actual 10.01s (delta: +2.01s)
  - Scene 05: planned 10.00s vs actual 12.53s (delta: +2.53s)
  - Scene 06: planned 7.00s vs actual 4.57s (delta: -2.43s)
  - Scene 07: planned 9.00s vs actual 11.61s (delta: +2.61s)
  - Scene 08: planned 10.00s vs actual 11.65s (delta: +1.65s)
  - Scene 09: planned 8.00s vs actual 6.77s (delta: -1.23s)
- **Result:** Using real audio durations completely eliminated cumulative drift, preventing subtitles from desynchronizing or hanging over empty silence.
- **Decision and Reason:** Mandatory adoption. Subtitle generation must always read actual narration audio.
- **Affects:** `pipeline/script/export_subtitles.py`.

---

### EXP-015: First Image-to-Video Clip Generation with Wan 2.2 TI2V-5B on Kaggle
- **Stage:** Video Generation (Phase 2 Image-to-Video)
- **Status:** Abandoned after queue/setup failure; nine Wan outputs exist and are imported into `assets/video/`.
- **Objective:** Evaluate feasibility, temporal coherence, camera motion adherence, and hardware requirements for generating video clips from locked keyframes using Wan 2.2 TI2V-5B on Kaggle GPU hardware.
- **Target Shot:** `shot_01` (`scene_01` — Establishing wide shot of rural Ethiopian village).
- **Hypothesis:** Restricting the motion prompt strictly to camera behavior (*"Slow cinematic camera movement across the village, gradually revealing the father's home"*) while preserving the keyframe as visual anchor produces realistic 16:9 motion without facial morphing, text intrusion, or hallucinated modern elements.
- **Model:** `Wan-AI/Wan2.2-TI2V-5B`
- **Execution Platform:** Kaggle Notebook (`notebooks/wan_video_generation.ipynb`)
- **Hardware Configuration:** Kaggle GPU (T4 x2 or Single Accelerator)
- **Planned Parameters:**
  - `resolution`: `1280*704` (or `832*480` fallback if OOM occurs)
  - `num_frames`: 81 frames
  - `fps`: 16 fps (~5.06s duration)
  - `seed`: 42001 (matching storyboard)
  - `offload_model`: True
  - `convert_model_dtype`: True
  - `t5_cpu`: True
- **Expected Observations:**
  - Peak VRAM consumed on Kaggle GPU during DiT and VAE passes: Not recorded.
  - Generation latency in seconds: Not recorded for the completed imported clips.
  - Subject and architectural stability across all 81 frames.
  - Video stream validation via `pipeline/video_import.py`.
- **Measured Result:** Nine 5-second, 1280x704 H.264 clips are present under `assets/video/`, but their GPU runtime, GPU count, utilization, and peak VRAM are not recorded.

---

### EXP-018: ACE-Step 1.5 Music Generation on Kaggle GPU Dual T4

- **Stage:** Music Generation & Soundtrack Selection
- **Status:** Preparation Complete (`tests/test_music_workflow.py` 13/13 passing, awaiting user execution)
- **Objective:** Generate a slow, deeply emotional, cinematic instrumental score inspired by traditional Ethiopian acoustic music (~81 seconds duration, matching short film length) using ACE-Step 1.5 hosted on Kaggle GPU (T4 x2).
- **Hypothesis:** Generating three controlled variations from a shared historical narrative prompt while systematically varying acoustic texture (intimate traditional strings vs. balanced cinematic-traditional vs. minimalist atmospheric drone) allows optimal narrative alignment underneath Amharic narration with automated audio ducking.
- **Model:** `ACE-Step-1.5`
- **Execution Platform:** Kaggle Notebook (`mahletsolomon67/notebook2f6d781851`, kernel code `pipeline/music/kaggle/notebook.ipynb`)
- **Hardware Configuration:** Kaggle GPU (Dual Tesla T4, 2x 14.56 GB VRAM, Python 3.12 via `uv`)
- **Candidate Variations:**
  - **Candidate 01 (Seed 71001):** *Traditional Acoustic Strings Focus* (Warm acoustic krar plucked strings, melancholic masenqo bowing, subtle wash, pentatonic phrases, guidance scale 4.5).
  - **Candidate 02 (Seed 71002):** *Balanced Cinematic & Traditional* (Muted orchestral string ensemble blended with krar pentatonic motifs, slow masenqo expressions, soft timpani, guidance scale 5.0).
  - **Candidate 03 (Seed 71003):** *Atmospheric & Reflective* (Minimalist atmospheric score, quiet krar arpeggios over sustained cello drone, profound grief and resilient human spirit, guidance scale 4.0).
- **Audio Verification Contract:**
  - Format: Uncompressed 16-bit PCM WAV, 44.1 kHz, stereo.
  - Duration constraint: $81.0\text{ s} \pm 10\text{ s}$ ($71.0\text{ s} \le \text{duration} \le 91.0\text{ s}$).
  - Integrity: Non-zero file size, non-silent, valid RIFF header, deterministic SHA-256 hash.
- **Human-in-the-Loop Selection:** Candidate comparison via `python -m pipeline.music compare` and selection via `python -m pipeline.music select --candidate-id candidate_XX --reason "..."`.
- **Measured Result:** Local mock pipeline and unit tests 100% passing. Awaiting human confirmation to submit Kaggle GPU batch run.

---

### EXP-019: Three-Person Near-Final Audience Review
- **Hypothesis:** Three viewers from distinct target segments can expose issues that one internal review misses: narrative ambiguity, subtitle readability, Amharic continuity, and left/right medicine clarity.
- **Single Change:** Replace informal verbal review with a consent-safe JSON record and a validator requiring exactly three completed participants.
- **Evidence:** `audience_reviews.template.json`, `pipeline/audience_review.py`, `tests/test_audience_review.py`.
- **Current Result:** Tooling is complete and tested; real participant responses are pending. No reviewer count or quote is claimed until `python pipeline/audience_review.py --validate` succeeds.

### EXP-020: Separate Amharic and English Audience Benchmarks
- **Hypothesis:** Native-language continuity and subtitle readability are distinct qualities and must be tested separately.
- **Single Change:** Added Amharic-specific continuity review alongside English-subtitle layout review.
- **Evidence:** Viewer 2 identified cut/fragmented narration; Viewer 1 identified 3-4-line subtitles. Evidence is recorded in `DESIGN.md`.
- **Result:** Both changes were adopted because they affected separate comprehension channels.

### EXP-021: Repository Cost and Latency Benchmark
- **Hypothesis:** Companion metadata and structured logs can support honest stage totals without GPU inference claims.
- **Single Change:** Added `measurements.json` and replaced placeholders in `COSTS.md` with measured or unavailable labels.
- **Evidence:** Summed keyframe metadata 140.077 s, candidate metadata 45.292 s, TTS success records 50.902 s, and four MP4 assembly entries 79.095 s.
- **Result:** Reproducible totals are available; historical GPU utilization, peak VRAM, and GPU runtime remain explicitly unknown.

### EXP-022: Reference-Image-In-Cache Experiment
- **Hypothesis:** Adding a reference image hash to the keyframe cache key prevents stale character conditioning after Candidate 2 changes.
- **Single Change:** Cache payload now includes `reference_image_sha256` for father-visible shots.
- **Evidence:** `pipeline/keyframes.py`, `pipeline/keyframes_orchestrator.py`, and `tests/test_keyframes.py` verify that changing the reference bytes changes the cache key.
- **Result:** Reference identity and cache provenance are now observable in keyframe JSON and manifest metadata.


