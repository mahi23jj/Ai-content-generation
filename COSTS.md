# Cost & Performance Tracking: "The Two Medicines" (ሁለቱ መድኃኒቶች)

This ledger tracks external API usage, compute resources, execution latencies, and billing across all generative stages.

> [!IMPORTANT]
> Cost numbers must reflect actual invoices, provider dashboard reports, or documented list pricing. Do not invent estimates or fabricate performance benchmarks.

---

## Tracking Template

Each batch run or model operation should record:
- **Provider & Model:** API vendor and exact model endpoint.
- **Operation:** Type of inference (TTS, image gen, video synthesis, audio processing).
- **Volume / Calls:** Number of requests or units processed (tokens, characters, seconds).
- **Latency:** Average and total round-trip wall-clock time.
- **GPU Time:** Total GPU seconds consumed if running local or dedicated infrastructure.
- **Actual Cost (USD):** Real billed amount based on provider usage.
- **List-Price Equivalent (USD):** Estimated rack rate for external reproducibility.
- **Notes:** Caching efficacy, retries, or rate limit occurrences.

---

## Production Stage Cost Summary

| Stage | Provider / Model | Total Calls | Total Latency (s) | GPU Hours | Actual Cost ($) | List Price ($) | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Validation** | Local Python / JSON Schema | Local | 0.31s | 0.0 | $0.00 | $0.00 | Implemented & verified |
| **Narration (TTS)** | Google Gemini TTS | 0 | 0.0s | 0.0 | $0.00 | $0.00 | Phase 1 (Planned) |
| **Music Placeholder** | Royalty-Free / Synthetic | 0 | 0.0s | 0.0 | $0.00 | $0.00 | Phase 1 (Planned) |
| **Keyframes** | *Deferred to Phase 2* | 0 | 0.0s | 0.0 | $0.00 | $0.00 | Not started |
| **Video Shots** | *Deferred to Phase 2* | 0 | 0.0s | 0.0 | $0.00 | $0.00 | Not started |
| **Assembly & Render**| Local FFmpeg | 0 | 0.0s | 0.0 | $0.00 | $0.00 | Local compute |
| **Total** | | **0** | **0.0s** | **0.0** | **$0.00** | **$0.00** | Foundation Phase |

---

## Detailed Run Ledger

| Run Date | Stage | Model Endpoint | Units Processed | Latency | Cost (USD) | Status | Log Ref |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| *Awaiting Phase 1 TTS generation runs* | - | - | - | - | - | - | - |
