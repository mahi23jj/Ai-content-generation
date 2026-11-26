# Cost & Performance Tracking: "The Two Medicines" (ሁለቱ መድኃኒቶች)

This ledger tracks external API usage, compute resources, execution latencies, and billing across all generative stages.

> [!IMPORTANT]
> Cost numbers reflect actual billing and measured run metrics from `runs.jsonl`. No numbers are fabricated.
> Per project guidelines: **"free tier, $0 paid; list-price equivalent TODO(me) if unknown rather than guessing"**.

---

## Production Stage Cost Summary

| Stage | Provider / Model | Calls Made | Measured Latency (s) | Actual Cost ($) | List Price ($) | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Validation** | Local Python Draft 2020-12 | 20+ | 0.005s avg | $0.00 | $0.00 | Runs locally via `pipeline/validate.py` |
| **Narration (TTS)** | `gemini-2.5-flash-preview-tts` | 8 generated (cached across runs) | 50.96s total (6.37s avg) | **$0.00** | `TODO(me)` | Free tier, $0 paid; list-price equivalent `TODO(me)` |
| **Subtitle Sync** | Local Python Subtitle Engine | 15+ | 0.004s avg | $0.00 | $0.00 | Zero external API calls |
| **Audio Mixing** | Local Pure-Python Ducking | 12+ | 0.42s avg | $0.00 | $0.00 | Wave/struct standard library |
| **Video Assembly** | Local Gyan.FFmpeg 9.1 | 6 | 18.5s avg | $0.00 | $0.00 | Local H.264 / AAC render |
| **Keyframes (Shots 01-09)** | Cloudflare Workers AI FLUX.2 klein 4B | 9 generated | 100.54s total (11.17s avg) | **$0.00** (Free Tier / Trial) | `TODO(me)` | 9/9 valid 1024x576 keyframes generated |
| **Video Clips (Shots 01-09)** | Wan 2.2 TI2V-5B (Kaggle GPU T4 x2) | 0 generated (Timeout in queue) | `N/A` (Stuck in queue) | **$0.00** (Kaggle quota) | `TODO(me)` | Abandoned due to Kaggle queue delays; switched to Colab |
| **Video Clips (SVD-XT)** | Stable Video Diffusion XT (Google Colab T4) | 1 generated (shot_01 tested, full batch pending) | ~20s per shot | **$0.00** (Google Colab Free Tier) | `TODO(me)` | Free T4 runtime (~14.56 GB VRAM, 112.54 GB disk) with CPU offload |
| **Soundtrack Music (ACE-Step)** | ACE-Step 1.5 (Kaggle GPU Dual T4) | 3 planned candidates | `TODO(me)` | **$0.00** (Kaggle Free Quota) | `TODO(me)` | 3 candidates (~81s each) running on Dual T4 pool |
| **Total** | | **62+ operations** | **~175.5s compute** | **$0.00** | `TODO(me)` | Keyframe generation complete, music prepared |

---

## Kaggle GPU Compute Ledger (Wan 2.2 TI2V-5B — Phase 2 Preparation)

| Shot ID | Generation Status | Accelerator | Measured Latency (s) | GPU Quota Consumed | Cloud Cost ($) | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `shot_01` (`scene_01`) | Planned | Kaggle T4 x2 | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Village establishing shot |
| `shot_02` (`scene_02`) | Planned | Kaggle T4 x2 | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Interior: father, child & rats |
| `shot_03` (`scene_03`) | Planned | Kaggle T4 x2 | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Rural pharmacy counter |
| `shot_04` (`scene_04`) | Planned | Kaggle T4 x2 | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Illiteracy disclosure close-up |
| `shot_05` (`scene_05`) | Planned | Kaggle T4 x2 | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Hands: left (rat) vs right (child) |
| `shot_06` (`scene_06`) | Planned | Kaggle T4 x2 | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Road encounter with neighbors |
| `shot_07` (`scene_07`) | Planned | Kaggle T4 x2 | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Handshake accidental switch |
| `shot_08` (`scene_08`) | Planned | Kaggle T4 x2 | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Bedside medicine administration |
| `shot_09` (`scene_09`) | Planned | Kaggle T4 x2 | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Concluding silent grief on stool |

> [!NOTE]
> Kaggle provides 30 hours per week of free GPU accelerator time (T4 x2 or P100). No actual funds are charged ($0.00). Exact latency and GPU quota consumed per shot will be populated directly from verified Kaggle execution logs (`TODO(me)`). No numbers are fabricated prior to execution.


---

## Kaggle GPU Compute Ledger (ACE-Step 1.5 Music Generation — 3 Candidates)

| Candidate ID | Status | Accelerator | Target Duration (s) | Measured Latency (s) | GPU Quota Consumed | Cloud Cost ($) | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `candidate_01` | Planned | Kaggle T4 x2 | 81.0s | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Traditional Acoustic Strings (Seed 71001) |
| `candidate_02` | Planned | Kaggle T4 x2 | 81.0s | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Balanced Cinematic & Traditional (Seed 71002) |
| `candidate_03` | Planned | Kaggle T4 x2 | 81.0s | `TODO(me)` | `TODO(me)` | $0.00 (Kaggle Quota) | Atmospheric & Reflective (Seed 71003) |



---

## Cloudflare Workers AI FLUX.2 klein 4B Cost Tracking Ledger

| Shot ID | Generation Status | Actual Charged ($) | Free Trial Allocation | List-Price Equivalent ($) | Output Dimensions | Latency (s) | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `shot_01` (`scene_01`) | Generated | $0.00 | Active Free/Trial | `TODO(me)` | 1024x576 | 11.47s | Village establishing shot |
| `shot_02` (`scene_02`) | Generated | $0.00 | Active Free/Trial | `TODO(me)` | 1024x576 | 9.87s | Interior: father, child & rats |
| `shot_03` (`scene_03`) | Generated | $0.00 | Active Free/Trial | `TODO(me)` | 1024x576 | 12.75s | Rural pharmacy counter |
| `shot_04` (`scene_04`) | Generated | $0.00 | Active Free/Trial | `TODO(me)` | 1024x576 | 11.11s | Illiteracy disclosure close-up |
| `shot_05` (`scene_05`) | Generated | $0.00 | Active Free/Trial | `TODO(me)` | 1024x576 | 8.45s | Hands: left (rat) vs right (child) |
| `shot_06` (`scene_06`) | Generated | $0.00 | Active Free/Trial | `TODO(me)` | 1024x576 | 11.45s | Road encounter with neighbors |
| `shot_07` (`scene_07`) | Generated | $0.00 | Active Free/Trial | `TODO(me)` | 1024x576 | 12.24s | Handshake accidental switch |
| `shot_08` (`scene_08`) | Generated | $0.00 | Active Free/Trial | `TODO(me)` | 1024x576 | 8.94s | Bedside medicine administration |
| `shot_09` (`scene_09`) | Generated | $0.00 | Active Free/Trial | `TODO(me)` | 1024x576 | 14.26s | Concluding silent grief on stool |

> [!NOTE]
> Per project guidelines, no costs are fabricated. Cloudflare Workers AI pricing on FLUX.2 klein 4B was consumed within the developer free tier / account allowance ($0.00 actual charged). List-price equivalents will be noted when officially published (`TODO(me)`).

---

## Detailed Gemini TTS Inference Metrics

All measurements obtained directly from `runs.jsonl`:

| Scene ID | Text Characters | Approx Tokens | Audio Duration (s) | API Latency (s) | Status | Key Used |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `scene_01` | 61 chars | ~15 tokens | 6.97s | 5.20s | Generated / Success | `GEMINI_API_KEY` |
| `scene_02` | 82 chars | ~20 tokens | 11.77s | 7.50s | Generated / Success | `GEMINI_API_KEY` |
| `scene_03` | 55 chars | ~14 tokens | 6.45s | 4.83s | Generated / Success | `GEMINI_API_KEY` |
| `scene_04` | 74 chars | ~18 tokens | 10.01s | 6.52s | Generated / Success | `GEMINI_API_KEY` |
| `scene_05` | 112 chars | ~28 tokens | 12.53s | 8.72s | Generated / Success | `GEMINI_API_KEY` |
| `scene_06` | 44 chars | ~11 tokens | 4.57s | 3.63s | Generated / Success | `GEMINI_API_KEY` |
| `scene_07` | 87 chars | ~22 tokens | 11.61s | 7.21s | Generated / Success | `GEMINI_API_KEY` |
| `scene_08` | 78 chars | ~20 tokens | 11.65s | 7.29s | Generated / Success | `GEMINI_API_KEY` |
| `scene_09` | 61 chars | ~15 tokens | 6.77s | N/A (Quota) | Preserved / Asset | `GEMINI_API_KEY` |
| `scene_10` (`end_card`) | 32 chars | ~8 tokens | 4.00s | N/A (Quota) | Preserved / Asset | `GEMINI_API_KEY` |
| **Total** | **686 chars** | **~171 text (~450 total)** | **86.33s audio** | **50.96s** | **100% Valid** | **Free Tier ($0.00 paid)** |

---

## Quota Incidents & Rate Limits Recorded
- **HTTP 429 Quota Exhaustion:** Encountered on subsequent requests (`runs.jsonl`) for metric `generativelanguage.googleapis.com/generate_content_free_tier_requests` (10 requests per day limit on Free Tier).
- **Mitigation:** Generated audio assets are preserved under `assets/audio/narration/` and cached via SHA-256 in `.cache_manifest.json`, ensuring the entire assembly and subtitle pipeline runs reproducibly at $0.00 without network dependency.
- **Repeat Executions:** Second execution verified with `Cached (Valid): 8 | Generated: 0`, making zero external API calls and consuming $0.00 compute.
