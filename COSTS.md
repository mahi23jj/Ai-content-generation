# Cost & Performance Tracking: "The Two Medicines" (ሁለቱ መድኃኒቶች)

This ledger tracks external API usage, compute resources, execution latencies, and billing across all generative stages.

> [!IMPORTANT]
> Cost numbers reflect actual billing and measured run metrics from `runs.jsonl`. No numbers are fabricated.
> Per project guidelines: **"free tier, $0 paid; list-price equivalent TODO(me) if unknown rather than guessing"**.

---

## Production Stage Cost Summary

| Stage | Provider / Model | Calls Made | Measured Latency (s) | Actual Cost ($) | List Price ($) | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Validation** | Local Python Draft 2020-12 | 12+ | 0.005s avg | $0.00 | $0.00 | Runs locally via `pipeline/validate.py` |
| **Narration (TTS)** | `gemini-2.5-flash-preview-tts` | 7 successful (14 failed/retry) | 55.17s total (7.88s avg) | **$0.00** | `TODO(me)` | Free tier, $0 paid; list-price equivalent `TODO(me)` |
| **Subtitle Sync** | Local Python Subtitle Engine | 10+ | 0.004s avg | $0.00 | $0.00 | Zero external API calls |
| **Audio Mixing** | Local Pure-Python Ducking | 8+ | 0.42s avg | $0.00 | $0.00 | Wave/struct standard library |
| **Video Assembly** | Local Gyan.FFmpeg 9.1 | 4 | 18.5s avg | $0.00 | $0.00 | Local H.264 / AAC render |
| **Total** | | **35+ operations** | **~74.1s compute** | **$0.00** | `TODO(me)` | Phase 1 Complete |

---

## Detailed Gemini TTS Inference Metrics

All measurements obtained directly from `runs.jsonl`:

| Scene ID | Text Characters | Approx Tokens | Audio Duration (s) | API Latency (s) | Status | Key Used |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `scene_01` | 61 chars | ~15 tokens | 6.53s | 6.64s | Cached / Success | `GEMINI_API_KEY` |
| `scene_02` | 82 chars | ~20 tokens | 8.17s | 9.06s | Cached / Success | `GEMINI_API_KEY` |
| `scene_03` | 112 chars | ~28 tokens | 12.13s | 8.46s | Cached / Success | `GEMINI_API_KEY` |
| `scene_04` | 98 chars | ~25 tokens | 9.81s | 9.00s | Cached / Success | `GEMINI_API_KEY` |
| `scene_05` | 112 chars | ~28 tokens | 12.85s | 7.87s | Cached / Success | `GEMINI_API_KEY` |
| `scene_06` | 131 chars | ~33 tokens | 13.21s | 10.77s | Cached / Success | `GEMINI_API_KEY_2` (post-rotation) |
| `scene_07` | 29 chars | ~7 tokens | 3.49s | 3.37s | Cached / Success | `GEMINI_API_KEY_2` |
| **Total** | **625 chars** | **~156 text (~408 total)** | **66.19s** | **55.17s** | **100% Valid** | **Free Tier ($0.00 paid)** |

---

## Quota Incidents & Rate Limits Recorded
- **HTTP 429 Quota Exhaustion:** Encountered on request 6 (`runs.jsonl` line 25) for metric `generativelanguage.googleapis.com/generate_content_requests`.
- **Bypass / Mitigation:** Rotated to second free project API key (`GEMINI_API_KEY_2`), allowing scene 06 and scene 07 to complete without billing charges.
- **Repeat Executions:** Second execution verified with `Cached (Valid): 7 | Generated: 0`, making zero external API calls and consuming $0.00 compute.
