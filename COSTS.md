# Cost & Performance Analysis: "The Two Medicines"

**Report date:** 2026-11-26

**Primary evidence:** `runs.jsonl`, `assets/*` companion metadata, notebooks, and model/API documentation.

## Concise Summary

- **Actual cash expenditure:** $0.00 from repository evidence. The project used Gemini free/trial access, Cloudflare free/trial access, Kaggle free GPU quota, Google Colab free access, and local CPU tools.
- **Measured item latency:** 45.292 seconds for four character-reference candidates, 140.077 seconds for nine keyframe companion metadata, and 50.902 seconds for eight successful Gemini TTS generations.
- **Measured GPU utilization:** No valid peak or mean GPU-utilization record is available for historical generation. The Colab/Kaggle baseline snapshots show idle GPUs and are not generation measurements.
- **Completed visual outputs:** All nine keyframes and all nine 5-second 1280x704 Wan video clips are present. GPU inference runtime and VRAM for those clips are not recorded.
- **Music:** Three 81-second WAV candidates and one human-selected candidate are present. The `elapsed_seconds` values (0.50-0.55 s) are local mock/import metadata, not Kaggle GPU inference measurements.
- **Historical uncertainty:** The Wan, SVD-XT, and ACE-Step notebook pipelines prepared or imported outputs, but no reproducible generation telemetry bundle establishes GPU runtime or peak VRAM.

## 1. Project Compute Overview

| Stage | Evidence-backed status | Platform | GPU/compute classification |
|---|---|---|---|
| Storyboard and validation | Completed locally | Local Python | CPU, no external charge |
| Character reference candidates | 4 images generated | Cloudflare Workers AI | Provider-side GPU, local GPU time not recorded |
| Keyframes | 9 valid 1024x576 images | Cloudflare Workers AI | Provider-side GPU, local GPU time not recorded |
| Wan 2.2 TI2V-5B video | 9 imported 5-second clips present | Kaggle/remote | GPU runtime and peak VRAM not recorded |
| Stable Video Diffusion XT test | Notebook and bundle prepared | Google Colab T4 | One completed baseline snapshot; no complete generation telemetry |
| Gemini TTS | 8 scene audio files generated | Gemini API | API service; no GPU record needed |
| ACE-Step 1.5 music | 3 candidates imported; candidate 02 selected | Kaggle/remote | Actual GPU runtime and peak VRAM not recorded |
| Subtitles and assembly | Completed locally | Local Python/FFmpeg | CPU/local binary, no GPU |

## 2. Actual Hardware and Runtime Environments

### Google Colab baseline
- Hardware: one NVIDIA Tesla T4
- Total VRAM in the collected diagnostic: 15,360 MiB
- Initial VRAM usage: 547 MiB
- Initial GPU utilization: 0%
- Driver/CUDA: 580.82.07 / CUDA 13.0
- System RAM/disk snapshot: 12.67 GB RAM and 112.54 GB free disk

### Kaggle baseline
- Hardware: two separate NVIDIA Tesla T4 GPUs
- Each GPU: 15,360 MiB total VRAM
- Initial VRAM usage: 3 MiB on each GPU
- Initial GPU utilization: 0% on each GPU
- Driver/CUDA: 580.178.04 / CUDA 13.0

These are idle baseline snapshots, not peak-generation measurements. Kaggle's two GPUs are separate devices: the repository does not establish that both were active for a completed generation.

## 3. Baseline GPU Readings

| Environment | GPU count available | GPU count observed active | Initial utilization | Initial VRAM |
|---|---:|---:|---:|---:|
| Google Colab | 1 | 0 at baseline | 0% | 547 MiB |
| Kaggle | 2 | 0 at baseline | 0% on each | 3 MiB on each |

## 4. Stage-by-Stage Latency and GPU Usage

The Cloudflare latencies are API/request round-trip or generation values stored in companion metadata. They are not a local GPU allocation measurement.

| Stage | Platform | Model/tool | GPU count | Number of items | Measured wall-clock time | GPU utilization | Peak VRAM | GPU-minutes | Evidence/status |
|---|---|---|---:|---:|---:|---|---|---:|---|
| Reference candidates | Cloudflare | FLUX.2 klein 4B | 0 local / provider unknown | 4 | 45.292 s | Not recorded | Not recorded | Not recorded | Candidate JSON metadata: 13.803, 9.499, 11.325, 10.665 s |
| Keyframes | Cloudflare | FLUX.2 klein 4B | 0 local / provider unknown | 9 | 140.077 s | Not recorded | Not recorded | Not recorded | Latest companion JSON metadata |
| Narration | Gemini API | gemini-2.5-flash-preview-tts | 0 local / provider managed | 8 | 50.902 s | Not applicable | Not applicable | Not applicable | `runs.jsonl`: scenes 01-08 successful generation latency |
| Wan video clips | Kaggle | Wan 2.2 TI2V-5B | Not recorded | 9 outputs | Not recorded | Not recorded | Not recorded | Not recorded | 9 valid 5-second output metadata files; no generation telemetry |
| SVD-XT test | Google Colab | Stable Video Diffusion XT | 1 T4 configured, actual inference unknown | Notebook prepared | Not recorded | Baseline 0% | Initial 547 MiB only | Not recorded | Baseline diagnostic only |
| Music candidates | Kaggle | ACE-Step 1.5 | Not recorded | 3 candidates | 81 s output each | Not recorded | Not recorded | Not recorded | Valid 81-second WAV candidates; 0.50-0.55 s metadata fields are local/import values |
| Subtitles | Local | Python | 0 | 16 cues | 0.140 s across 10 logged runs | 0% | 0 MiB | 0 | `runs.jsonl` |
| MP4 assembly | Local | Python + FFmpeg | 0 | 4 recorded MP4 runs | 79.095 s across four MP4 log entries | 0% | 0 MiB | 0 | `runs.jsonl` assembly entries |

### Keyframe and reference latencies

**Character reference candidates:**

| Item | Latency (s) |
|---|---:|
| candidate_01 | 13.803 |
| candidate_02 | 9.499 |
| candidate_03 | 11.325 |
| candidate_04 | 10.665 |
| **Total / average** | **45.292 / 11.323** |

**Latest keyframe metadata:**

| Shot | Latency (s) |
|---|---:|
| shot_01 | 8.505 |
| shot_02 | 15.640 |
| shot_03 | 15.386 |
| shot_04 | 16.341 |
| shot_05 | 13.422 |
| shot_06 | 19.126 |
| shot_07 | 14.882 |
| shot_08 | 14.616 |
| shot_09 | 22.159 |
| **Total / average** | **140.077 / 15.564** |

## 5. Peak VRAM and GPU Utilization

No historical peak-VRAM or mean-GPU-utilization samples were recovered for the completed Cloudflare, Wan, SVD-XT, or ACE-Step runs.

- The Kaggle and Colab idle readings are not inference measurements.
- The Wan notebook contains telemetry code intended for future runs, but no per-shot CSV or generation summary was found with actual samples.
- The Colab notebook records `peak_vram_mb` in its generation loop, but no executed shot metadata containing a value was found.
- The music candidate metadata's sub-second `elapsed_seconds` fields correspond to local mock/import workflow execution, not GPU inference.

## 6. Actual Spending

| Category | Known actual cash spend |
|---|---:|
| Gemini TTS | $0.00 in repository evidence |
| Cloudflare Workers AI keyframes/references | $0.00 in repository evidence |
| Kaggle GPU | $0.00 from free quota |
| Google Colab GPU | $0.00 from free environment |
| Local assembly/subtitle software | $0.00 |
| **Known total** | **$0.00** |

This is not a claim that the hosted compute had no economic value. It is only the recorded cash expenditure.

## 7. List-Price Compute Equivalent

### NVIDIA T4 reference

Google Colab publicly lists Tesla T4 runtime at **$0.42 per hour** in the table of Colab paid runtime pricing. Access date: 2026-11-26. Currency: USD.

Source: https://cloud.google.com/colab/pricing

The project has no measured historical T4 generation runtime, so GPU-hours and equivalent T4 cost for Wan, SVD-XT, or ACE-Step cannot be calculated honestly.

### Recorded API equivalent

Google Cloud lists Gemini 2.5 Flash TTS text input at **$0.50 per 1 million text tokens** and audio output at **$10.00 per 1 million audio tokens**.

Source: https://cloud.google.com/text-to-speech/pricing

The narration source contains approximately 171 text tokens across 686 characters for the eight successfully generated scenes. An input-only estimate is:

- 171 / 1,000,000 x $0.50 = **$0.0000855**

This is an input-text equivalent only. Audio-output token count is not recorded, and therefore no total TTS list-price cost is claimed.

Cloudflare publishes a general Workers AI neuron price of $0.011 per 1,000 neurons and 10,000 free neurons/day, but no verified FLUX.2 klein 4B neuron consumption for these nine keyframes or four references was recovered. Source: https://developers.cloudflare.com/workers-ai/platform/pricing/

Therefore:

| Stage | Actual spend | GPU/API-hours | Equivalent cost |
|---|---:|---|---:|
| Character/reference/keyframe Cloudflare | $0.00 | Request count/time only | Not calculable from recovered neuron usage |
| Gemini TTS input | $0.00 | 686 characters / ~171 text tokens | Estimated $0.000086 input-only |
| Gemini TTS output | $0.00 | 86.33 seconds of existing audio | Not recorded: audio output token count unavailable |
| Wan/SVD-XT/ACE-Step | $0.00 | GPU runtime unavailable | Not calculable |

## 8. Frontier-Model Comparison

No frontier image-to-video model was actually tested by this project. The following is research-only.

| Model/service | Provider | Task | Access available? | Public pricing/evidence | Quality/capability comparison | Evidence |
|---|---|---|---|---|---|---|
| Veo 3 / 3.1 | Google | I2V and text-to-video | Research: API access depends on account/region | Veo 3 published at $0.40/s; Fast at $0.15/s in the 2025 Google developer announcement. Veo 3.1 documentation lists 4/6/8-second clips, 720p/1080p, 9:16 and 16:9, image-to-video, 24 fps | Likely stronger native motion and character consistency, plus 9:16 support; no project comparison test | Google Developer Blog: https://developers.googleblog.com/en/veo-3-and-veo-3-fast-new-pricing-new-configurations-and-better-resolution/ |
| Runway Gen-4.5 | Runway | I2V/T2V | Research: Standard plan or API credits | 12 credits per second per Runway app pricing; API credit-to-dollar conversion is managed separately | Visual-reference and character consistency features may reduce retakes; no project test | https://help.runwayml.com/hc/en-us/articles/46974685288467-Creating-with-Gen-4-5 |
| Wan 2.2 TI2V-5B | Open model used locally/Kaggle | I2V | Project had Kaggle/Colab paths | Open-model weights; 1280x704, 24 fps in upstream implementation; infrastructure and hardware are separate | Nine clips exist, but character continuity and motion quality are not benchmarked against frontier runs | https://github.com/Wan-Video/Wan2.2 |
| Stable Video Diffusion XT | Stability AI/open model | I2V | Notebook prepared | Model card reports 25 frames and an 4-second XT result; approximately 180 s on an A100 80 GB in upstream documentation | Lower-latency and hardware claims from another GPU are not transferable to T4 | https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt |

For nine 5-second equivalent final clips:

- Veo 3 at $0.40/s = $18.00 before retries.
- Veo 3 Fast at $0.15/s = $6.75 before retries.
- Actual Wan cost remains $0.00 paid, but GPU/runtime and retry cost are unavailable.

These estimates assume 5 seconds and published rates, and do not assume audio or retry behavior. They are not direct quality-equivalence estimates.

## 9. Measurement Methodology and Assumptions

1. Measured latency means a value present in `runs.jsonl` or a companion JSON metadata file.
2. API latency is wall-clock request/inference latency, not a local GPU allocation duration.
3. GPU-minutes are only recorded when a specific GPU actually ran for a measured interval.
4. The Kaggle two-GPU configuration is counted as two GPUs only if execution evidence proves both GPUs were used.
5. Baseline idle GPU readings are excluded from utilization and VRAM peak claims.
6. Cloudflare FLUX.2 prices are not inferred from Neurons without model-specific consumption evidence.
7. No out-of-pocket spend is inferred from free notebook or trial usage.

## 10. Missing Historical Measurements and Limitations

- Wan 2.2: no actual wall-clock generation, GPU-utilization, power, peak-VRAM, or per-GPU runtime record.
- SVD-XT: no complete Colab generation log or shot metadata found.
- ACE-Step: no Kaggle GPU telemetry; candidate metadata values under 1 second are not GPU inference durations.
- Cloudflare: provider-side GPU identity and runtime are unavailable.
- Peak VRAM: unavailable across every historical generative GPU stage.
- Actual cash charges: account billing exports or provider invoices were not found.
- Cloudflare FLUX.2 exact paid neuron consumption: unavailable.
- Gemini audio-output tokens: unavailable.

## 11. Cost/Performance Observations

- The project completed substantial local and hosted output generation with $0.00 recorded cash spend.
- Nine keyframes and nine 5-second Wan clips provide a complete asset set even though GPU telemetry is incomplete.
- The largest documented API latency is keyframe generation at 140.077 seconds across nine companion metadata records.
- The TTS API completed eight scenes in 50.902 seconds of recorded request latency.
- Free-tier and free-notebook usage can provide valuable assets but is not an accurate substitute for measured GPU cost or service reliability.
- A frontier hosted video service could simplify orchestration but would cost approximately $6.75-$18.00 for 45 seconds of Veo output before retries at the published Veo 3 rates.

## 12. Recommendations for Future Runs

Instrument future stages with start/end timestamps, platform, GPU model, GPU count, `nvidia-smi` samples, PyTorch peak allocated/reserved VRAM, inference-only elapsed time, and output metadata.

Use:

- `torch.cuda.reset_peak_memory_stats()` before each shot
- `torch.cuda.synchronize()` after generation
- `torch.cuda.max_memory_allocated()` and `max_memory_reserved()` after synchronization
- `nvidia-smi --query-gpu=index,utilization.gpu,memory.used,power.draw`
- Existing `runs.jsonl` for the start/end and final summary

Do not estimate GPU runtime from the number of available GPUs. Record which GPU indices were active and whether each stage ran setup, download, model load, generation, decoding, or post-processing separately.
