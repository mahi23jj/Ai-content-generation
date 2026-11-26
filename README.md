# The Two Medicines (ሁለቱ መድኃኒቶች)

An emotional, nostalgic historical drama short-film project set in rural Ethiopia during the Derg era, inspired by historic literacy awareness campaigns.

- **Title (Amharic):** ሁለቱ መድኃኒቶች
- **Title (English):** The Two Medicines
- **Genre:** Historical Drama / Social Awareness
- **Target Runtime:** 60–90 seconds (~81 seconds)
- **Primary Spoken Language:** Amharic (`am-ET` / `am`)
- **Subtitle Language:** English (`en`)
- **Target Formats:** 16:9 (cinematic widescreen) and 9:16 (vertical mobile)

---

## 1. Project Overview & The Story

Set in the Ethiopian highlands during the early 1980s, the story follows an ordinary peasant father who cannot read or write. Desperately concerned for his infant child burning with fever and troubled by rats infesting his home, he visits a rural pharmacy.

The pharmacist offers to label the containers, but the father cannot read or write. Instead, the pharmacist gives verbal instructions:
1. Rat poison in his left hand.
2. Sick child's medicine in his right hand.

Holding the containers rigidly apart, the father rushes home along a dusty trail. On his journey, he encounters respected villagers. During warm, traditional two-handed greetings and handshakes, the medicine containers inadvertently switch hands.

Upon returning to his home, he lovingly gives his child the medicine from his right hand. Tragic realization strikes as the child passes away from the poison, reminding us of the life-and-death importance of reading and writing.

> [!IMPORTANT]
> **Dramatization Notice:** This film is a dramatic historical fiction inspired by Derg-era public literacy awareness promotions (Meserete Timihirt / መሠረተ ትምህርት). It is a work of dramatic fiction and does not depict a verified historical incident or specific historical persons.

---

## 2. Current Development Phase

We are executing **Phase 1: The Story and the Radio Cut**.

- **Goal of Phase 1:** Establish the repository architecture, validate the central storyboard contract, generate Amharic voiceover narration (via Gemini TTS), add placeholder traditional music, and produce a black-screen **Narration-Only Radio Cut** with English subtitles for audience feedback.
- **Implemented Components:**
  - Storyboard JSON Schema & Validator (`pipeline/validate_storyboard.py`)
  - Gemini TTS Narration Generator (`pipeline/narration/generate_tts.py`)
  - English Subtitle Generator (`pipeline/script/export_subtitles.py`)
  - Audio Assembly & Video Radio Cut (`pipeline/assemble/radio_cut.py`)
  - End-to-end Phase 1 Runner (`pipeline/run_phase1.py`)

---

## 3. Prerequisites and Environment Setup

### System Requirements
- Python 3.10+ (tested on Python 3.14)
- Git

### FFmpeg Installation & Graceful Fallback
Audio mixing and ducking run in **pure Python** (using `wave` and `struct`) with zero binary dependencies.

- **If FFmpeg is NOT installed:** The pipeline gracefully degrades: master mixed audio is written to `outputs/radio_cut_v1_audio.wav` and subtitles to `outputs/radio_cut_v1.en.srt`, logging status `ok_fallback_wav` to `runs.jsonl`. It exits with code 0.
- **If FFmpeg is installed:** The pipeline automatically renders `outputs/radio_cut_v1.mp4` (H.264 + AAC, black canvas with burned-in subtitles), logging status `ok_mp4`.

**To install FFmpeg on your platform:**
- **Windows:** `winget install Gyan.FFmpeg`
- **macOS:** `brew install ffmpeg`
- **Ubuntu / Debian:** `sudo apt update && sudo apt install -y ffmpeg`

### Installation
Install required Python dependencies:

```bash
pip install httpx jsonschema pytest pyyaml
```

### Makefile Automation
The repository includes a standard `Makefile` for one-command execution:

```bash
make validate    # Validate storyboard against Draft 2020-12 schema
make narration   # Generate Amharic TTS audio with SHA-256 caching & key rotation
make subtitles   # Export synchronized English SRT/VTT subtitles
make radio_cut   # Assemble master audio WAV and render MP4 radio cut
make test        # Run comprehensive pytest test suite
make all         # Execute full Phase 1 sequence end-to-end
```

### Environment Variable (`GEMINI_API_KEY`) Setup
The narration module requires a Gemini API key supplied via the `GEMINI_API_KEY` environment variable.

In PowerShell:
```powershell
$env:GEMINI_API_KEY="your_actual_api_key_here"
```

In Command Prompt (cmd):
```cmd
set GEMINI_API_KEY=your_actual_api_key_here
```

In Linux / macOS Bash:
```bash
export GEMINI_API_KEY="your_actual_api_key_here"
```

Alternatively, configure your local `.env` file in the project root:
```env
GEMINI_API_KEY=your_actual_api_key_here
```
*(The `.env` file is git-ignored to prevent credential leaks. Never commit real keys.)*

---

## 4. Pipeline Modules & How to Run

### A. Validate the Storyboard
```bash
python pipeline/validate_storyboard.py
```

### B. Generate Amharic Narration (Gemini TTS)
Reads all 7 Amharic narration lines directly from `storyboard.json` (scenes 1–6 plus the end-card) and saves individual files to `assets/audio/narration/scene_01.wav` through `scene_07.wav`.

**Model & Voice Configuration:**
- Model: `gemini-2.5-flash-preview-tts`
- Voice: `am-ET-Standard-B`
- Language: `am-ET`
- Sample Rate: 24,000 Hz (16-bit Mono PCM)

**Generate all narration segments:**
```bash
python pipeline/narration/generate_tts.py
```

**Regenerate a single scene (e.g. scene 03):**
```bash
python pipeline/narration/generate_tts.py --scene scene_03 --force
```

**Force regeneration of all scenes:**
```bash
python pipeline/narration/generate_tts.py --force
```

### C. Export English Subtitles (SRT & VTT)
Generates non-overlapping English subtitles from each scene's `subtitle` field (and the end-card's English text). If narration audio files exist, it dynamically synchronizes subtitle timestamps with the actual measured audio durations:

```bash
python pipeline/script/export_subtitles.py
```

Outputs:
- `assets/subtitles/subtitles.srt`
- `assets/subtitles/subtitles.vtt`

### D. Provide Placeholder Music
To provide your own traditional Ethiopian instrumental track (e.g., washint or krar):
1. Place a 16-bit WAV audio file at `assets/audio/placeholder_music.wav`.
2. Or specify custom path via `--music <path_to_wav>`.

*If no custom music file is provided, the assembly script automatically generates a gentle, royalty-free Ethiopian pentatonic acoustic drone (Tizita/Anchihoye scale) as a synthetic background.*

### E. Assemble the Radio Cut
Mixes the 7 narration segments with the placeholder music, applies automatic volume ducking under speech, and renders the black-screen video with burned-in subtitles:

```bash
python pipeline/assemble/radio_cut.py
```

Outputs:
- Master audio: `outputs/radio_cut_v1_audio.wav`
- Video radio cut: `outputs/radio_cut_v1.mp4`

### F. Run the Complete Phase 1 Pipeline
Run all Phase 1 stages sequentially with a single command:

```bash
# Full pipeline execution
python pipeline/run_phase1.py

# Or skip TTS generation if running without API key
python pipeline/run_phase1.py --skip-tts
```

---

## 5. How to Run Tests

The test suite validates schema compliance, narration extraction, subtitle formatting, audio mixing, ducking, and error handling using mocked API calls (zero external network requests or keys required):

```bash
python -m pytest tests/ -v
```

---

## 6. Expected Inputs and Outputs

| Component | Input Files | Output Files |
| :--- | :--- | :--- |
| **Validator** | `storyboard.json`, `schema/storyboard.schema.json` | Console validation report |
| **Narration TTS** | `storyboard.json`, `$env:GEMINI_API_KEY` | `assets/audio/narration/scene_01.wav` .. `scene_07.wav` |
| **Subtitles** | `storyboard.json`, `assets/audio/narration/*.wav` | `assets/subtitles/subtitles.srt`, `assets/subtitles/subtitles.vtt` |
| **Radio Cut** | `assets/audio/narration/*.wav`, `assets/subtitles/subtitles.srt`, `[placeholder_music.wav]` | `outputs/radio_cut_v1_audio.wav`, `outputs/radio_cut_v1.mp4` |
| **Audit Logs** | Pipeline executions | `runs.jsonl` |

---

## 7. Timing & Synchronization Strategy and Known Limitations

1. **Scene-Level Synchronization:**
   - Subtitle cues and video duration are dynamically synchronized to the **exact measured length of the generated Amharic narration audio** for each scene.
   - Any deviation between planned storyboard duration and actual audio duration is calculated and logged to the console and `runs.jsonl`.
2. **Word-Level Subtitle Alignment (Known Limitation):**
   - In Phase 1, subtitles are delivered on a **scene-by-scene / sentence-level block** rather than word-by-word forced alignment, as Gemini TTS returns audio without word-level phoneme timestamps. Each scene's subtitle remains visible for the entire duration of that scene's narration segment.
3. **Pacing Preservation:**
   - Narration is never digitally sped up or truncated to force-fit planned durations; audio fidelity and emotional cadence are prioritized.
