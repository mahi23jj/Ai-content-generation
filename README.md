# The Two Medicines (ሁለቱ መድኃኒቶች)

An emotional, nostalgic historical drama short-film project set in rural Ethiopia during the Derg era, inspired by historic literacy awareness campaigns.

- **Title (Amharic):** ሁለቱ መድኃኒቶች
- **Title (English):** The Two Medicines
- **Genre:** Historical Drama / Social Awareness
- **Target Runtime:** 60–90 seconds (~75 seconds)
- **Primary Spoken Language:** Amharic (`am-ET`)
- **Subtitle Language:** English (`en`)
- **Target Formats:** 16:9 (cinematic widescreen) and 9:16 (vertical mobile)

---

## 1. Project Overview & The Story

Set in the Ethiopian highlands during the early 1980s, the story follows **Ato Wolde**, a humble, devoted peasant father who cannot read or write. Desperately concerned for his infant daughter burning with fever, he visits a rural clinic.

The clinic dispenser hands him two medicine containers:
1. Liquid fever relief syrup for his sick child in one hand.
2. Lethal rodenticide / rat poison for his plagued granary in the other hand.

The dispenser gives verbal instructions: *"Right hand for the child, left hand for the rats. Do not mix them up!"*

Clutching the medicines rigidly to keep them apart, the father rushes home along a dusty highland trail. On his journey, he encounters a respected village elder. Bound by Ethiopian tradition and reverence, he bows and extends both arms in a traditional two-handed greeting clasp. During the physical courtesy, the containers inadvertently switch hands.

Arriving at his thatched tukul, the father rushes to his ailing child. Trusting his memory of "which hand" holds the cure, he lovingly administers the medicine. Only after the tragic deed is done does he inspect the remaining container and see the unreadable warning label and red skull emblem.

### Purpose and Historical Context
The narrative is an original dramatized work inspired by public educational promotions broadcast during the Derg era for **Meserete Timihirt (መሠረተ ትምህርት / National Literacy Campaign)**. 

> [!IMPORTANT]
> **Dramatization Notice:** This film is a dramatic historical fiction inspired by public health and literacy educational promotions. It does not depict a verified historical incident or specific historical persons.

---

## 2. Current Development Phase

We are currently executing **Phase 1: The Story and the Radio Cut**.

- **Goal of Phase 1:** Establish the repository architecture, validate the central storyboard contract, generate Amharic voiceover narration (via Gemini TTS), add placeholder traditional music, and produce a black-screen **Narration-Only Radio Cut** for early human audience feedback.
- **Phase Status:** Repository foundation, schema validation, and documentation complete. Visual, video, and final film generation are deliberately deferred until audio pacing and narrative impact are validated by test listeners.

---

## 3. Repository Structure

```text
project-root/
├── README.md                           # Project introduction, setup, and usage guide
├── storyboard.json                     # Canonical production contract (scenes, prompts, narration)
├── schema/
│   └── storyboard.schema.json          # JSON Schema (Draft 2020-12) validating the storyboard
├── DESIGN.md                           # Creative choices, character design, audience & feedback plan
├── ARCHITECTURE.md                     # Pipeline architecture, data flow, logging & caching strategy
├── EXPERIMENTS.md                      # Experiment tracking template
├── FAILURES.md                         # Failure and bug resolution log
├── COSTS.md                            # Cost and latency audit log
├── ETHICS.md                           # Consent, cultural respect, and AI disclosure framework
├── runs.jsonl                          # Structured log of all pipeline model runs
├── config/
│   └── settings.example.yaml           # Pipeline settings template
├── pipeline/
│   ├── __init__.py
│   ├── validate_storyboard.py          # Storyboard schema validation script
│   ├── script/                         # Planned: Narration and script generation utilities
│   ├── keyframes/                      # Planned: Image generation stage
│   ├── shots/                          # Planned: Video generation stage
│   ├── music/                          # Planned: Music cue generation & alignment
│   ├── narration/                      # Planned: Amharic TTS generation
│   └── assemble/                       # Planned: Video & audio assembly
├── assets/
│   ├── references/                     # Historical photo & wardrobe references
│   ├── keyframes/                      # Generated keyframe images (planned)
│   ├── shots/                          # Generated video shots (planned)
│   ├── audio/                          # Narration, music, and foley audio tracks
│   ├── subtitles/                      # SRT and VTT subtitle files
│   └── fonts/                          # Authentic Ethiopic Fidel fonts
├── outputs/                            # Exported radio cuts and final film renders
├── cache/                              # Intermediate generation artifacts & hashes
└── tests/
    ├── __init__.py
    └── test_storyboard.py              # Test suite for schema compliance & constraints
```

---

## 4. Prerequisites and Environment Setup

### System Requirements
- Python 3.10+ (tested on Python 3.14)
- Git
- FFmpeg (required for later assembly phases)

### Installation
Clone the repository and install required Python packages:

```bash
# Clone the repository
git clone <repository-url>
cd AI-Content\ Generation

# Install Python dependencies
pip install jsonschema pytest pyyaml
```

Copy the environment and settings templates:
```bash
cp config/settings.example.yaml config/settings.yaml
cp .env.example .env
```

---

## 5. How to Validate the Storyboard

The project uses `storyboard.json` as the single source of truth across all production stages. To validate it against `schema/storyboard.schema.json`:

```bash
# Run validation directly via python
python pipeline/validate_storyboard.py

# Or run the pytest test suite
python -m pytest tests/
```

Expected output:
```text
[INFO] Validating storyboard against JSON Schema (Draft 2020-12)...
[SUCCESS] Storyboard validation passed with 0 errors!
```

---

## 6. Pipeline Execution & Asset Storage

### Implemented vs. Planned Stages

| Stage | Description | Status |
| :--- | :--- | :--- |
| **Stage 1: Validation** | Storyboard schema verification and duration sanity checks | **Implemented** |
| **Stage 2: Script Preparation** | Amharic phonetic normalization and subtitle alignment | Planned (Phase 1) |
| **Stage 3: Narration (TTS)** | Gemini Amharic TTS audio generation | Planned (Phase 1) |
| **Stage 4: Radio Cut Assembly** | Black-screen audio mix for feedback review | Planned (Phase 1) |
| **Stage 5: Keyframes** | Image generation for 9:16 and 16:9 shots | Planned (Phase 2) |
| **Stage 6: Motion Shots** | Video synthesis from keyframes and motion prompts | Planned (Phase 2) |
| **Stage 7: Music & Foley** | Traditional instrumentation scoring (krar, washint, masinqo) | Planned (Phase 2) |
| **Stage 8: Final Assembly** | Timeline composition, color grading, subtitles, 9:16 & 16:9 export | Planned (Phase 2) |

### Asset Storage Conventions
- Generated narration and music tracks will reside in `assets/audio/`.
- Generated subtitle files (`.srt`, `.vtt`) will be placed in `assets/subtitles/`.
- Intermediate cache hashes and model response payloads will be stored in `cache/`.
- Rendered review cuts (e.g. `radio_cut_v1.mp4`) and release exports will be saved in `outputs/`.
