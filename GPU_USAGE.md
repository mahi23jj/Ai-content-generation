# GPU Telemetry & Resource Monitoring Guide

This document defines the metrics, collection methodology, mathematical formulas, and analysis procedures for GPU usage during **Wan 2.2 TI2V-5B** (Kaggle) and **Stable Video Diffusion XT** (Google Colab) video generation.

---

## 1. Metrics Tracked

During video inference, two complementary telemetry mechanisms run simultaneously:
1. **System-Level Telemetry (`GPUSampler`)**: Background thread periodically polling `nvidia-smi` at 1.0s intervals.
2. **Process-Level Telemetry (PyTorch CUDA)**: Direct runtime queries of CUDA memory allocations.

| Metric | Source | Unit | Description |
| :--- | :--- | :--- | :--- |
| **GPU Utilization** | `nvidia-smi` | % (0–100) | Percentage of time the GPU compute cores were active during the sampling window. |
| **VRAM Allocated** | PyTorch | MB / GB | Memory currently occupied by PyTorch model tensors, activations, and KV cache. |
| **VRAM Reserved** | PyTorch / `nvidia-smi` | MB / GB | Total memory held by PyTorch caching allocator or driver. |
| **Peak VRAM** | `torch.cuda.max_memory_allocated` | MB / GB | Maximum VRAM allocated at any single point during the shot generation. |
| **Power Draw** | `nvidia-smi` | Watts (W) | Instantaneous electrical power consumption reported by NVIDIA telemetry sensors. |
| **GPU Temperature** | `nvidia-smi` | °C | Thermal sensor reading on the GPU die. |
| **Wall-Clock Time** | `time.time()` | Seconds (s) | Total elapsed time from generation start to file write completion. |
| **Active Inference Time** | Timer | Seconds (s) | Time spent exclusively in diffusion denoising steps (excluding model load and file save). |
| **Estimated Energy** | Calculated | Watt-hours (Wh) | Total electrical energy consumed across all active GPUs during generation. |

---

## 2. Sampling Methodology

### Background `GPUSampler` Thread
```python
# Periodic execution loop (every 1.0 second)
query = "index,utilization.gpu,memory.used,memory.free,temperature.gpu,power.draw"
cmd = ["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"]
```
- Operates in a non-blocking daemon thread.
- Samples are buffered in memory and flushed to a per-shot CSV:
  `outputs/monitoring/<shot_id>_gpu.csv`

### Isolated Per-Shot Memory Measurement
To prevent memory fragmentation from previous shots confounding measurements:
```python
if torch.cuda.is_available():
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
```
This guarantees that `torch.cuda.max_memory_allocated()` reflects strictly the current shot's inference requirements.

---

## 3. Mathematical Calculations

### 3.1 Mean GPU Utilization
$$\bar{U} = \frac{1}{N} \sum_{i=1}^{N} U_i \quad [\%]$$
Where $U_i$ is the GPU utilization percentage at sample $i$, and $N$ is the total sample count.

### 3.2 Mean Power Consumption
$$\bar{P} = \frac{1}{N} \sum_{i=1}^{N} P_i \quad [\text{Watts}]$$
Where $P_i$ is the sampled electrical power draw in Watts.

### 3.3 Energy Consumption (Watt-hours)
$$E_{\text{Wh}} = \bar{P} \times \left( \frac{t_{\text{elapsed}}}{3600} \right) \times N_{\text{GPUs}}$$
Where:
- $\bar{P}$ is the average power draw per GPU in Watts.
- $t_{\text{elapsed}}$ is the total generation duration in seconds.
- $N_{\text{GPUs}}$ is the number of active accelerator cards (e.g. 2 for Dual T4).

### 3.4 Kaggle Quota Consumption
$$\text{Quota Hours} = \left( \frac{t_{\text{wall-clock}}}{3600} \right) \times M_{\text{accelerator}}$$
Where $M_{\text{accelerator}}$ is the quota multiplier (Dual T4 counts as 2 GPU-hours per elapsed wall-clock hour).

---

## 4. Telemetry Output Structure

All generation runs produce structured output files for audit and reporting:

```
wan_outputs/
├── videos/
│   ├── shot_01.mp4
│   └── ...
├── metadata/
│   ├── shot_01_meta.json
│   └── ...
├── monitoring/
│   ├── shot_01_gpu.csv
│   └── ...
└── generation_summary.json
```

### Sample `shot_01_meta.json`:
```json
{
  "shot_id": "shot_01",
  "scene_id": "scene_01",
  "model": "Wan-AI/Wan2.2-TI2V-5B",
  "success": true,
  "elapsed_seconds": 182.4,
  "hardware_telemetry": {
    "sample_count": 182,
    "peak_vram_mb": 14210.5,
    "pytorch_peak_vram_mb": 13850.2,
    "mean_gpu_util_pct": 94.2,
    "peak_gpu_util_pct": 100.0,
    "mean_power_watts": 68.4,
    "estimated_energy_wh": 6.94,
    "telemetry_csv": "shot_01_gpu.csv"
  }
}
```

---

## 5. Dual T4 vs Single GPU VRAM Profile

### Verified Environment Diagnostics (Google Colab Free Tier - 2026-11-26):
```text
PyTorch Version: 2.14.1+cu130
CUDA Available:  True
GPU Model:       Tesla T4
Total VRAM:      14.56 GB (15,360 MiB)
System RAM:      12.67 GB
Free Disk Space: 112.54 GB
Driver Version:  580.82.07 | CUDA Version: 13.0
```

| Configuration | Usable VRAM | Wan 2.2 5B Strategy | SVD-XT Strategy | Status / Recommendation |
| :--- | :--- | :--- | :--- | :--- |
| **Kaggle Dual Tesla T4** (2x16GB) | ~15.0 GB each | FSDP DiT + FSDP T5 (`ulysses_size=2`) | N/A | High queue delay / batch session limits hit |
| **Google Colab Tesla T4** (1x16GB) | ~14.56 GB | Not recommended (risks OOM on single GPU) | FP16 + CPU Offload + VAE Slicing (~8.5–11.2 GB peak) | **Active & Verified Production Target** |
| **Single Tesla P100** (16GB) | ~15.8 GB | CPU Offload (`--offload_model --t5_cpu`) | Native FP16 | Alternative fallback |
| **Single A100** (40GB) | ~39.5 GB | Full Native VRAM (No offload) | Native FP16 | High-speed premium |

---

## 6. Measurement Limitations

1. **`nvidia-smi` Polling Latency**: Sensor queries introduce ~15–30ms latency; sampling at frequencies faster than 0.5s may cause sensor throttling.
2. **Driver Shared Overhead**: Driver and X-server baseline consumes ~300–500 MB VRAM independent of PyTorch allocations.
3. **Power Draw Reporting**: On certain virtualized cloud GPUs, power metrics may report `[Not Supported]`; in such cases, default TDP estimates (e.g. 70W for T4) are applied.
