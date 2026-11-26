# The Two Medicines (ሁለቱ መድኃኒቶች)

An emotional, nostalgic historical drama short-film project set in rural Ethiopia during the Derg era, inspired by historic literacy awareness campaigns.

- **Title (Amharic):** ሁለቱ መድኃኒቶች
- **Title (English):** The Two Medicines
- **Genre:** Historical Drama / Social Awareness
- **Target Runtime:** 60–90 seconds (~92 seconds)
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

## 2. Quickstart & One-Command Run

### Clean-clone setup

```bash
git clone <repository-url>
cd AI-Content-Generation
python -m pip install -r requirements.txt
cp .env.example .env
# Windows PowerShell: Copy-Item .env.example .env
```

Populate `.env` only with your own API credentials:

```text
GEMINI_API_KEY=
CLOUDFLARE_ACCOUNT_ID=
CLOUDFLARE_API_TOKEN=
```

Run the complete Phase 1 pipeline with a single command:

```bash
make all
```

Or run individual targets:

```bash
make validate    # Validates storyboard.json against schema
make narration   # Generates Amharic narration audio via Gemini TTS
make subtitles   # Generates synchronized English SRT subtitles
make radio_cut   # Builds master audio mix and black-screen video MP4
make test        # Runs automated pytest verification suite
```

The command is deterministic for assets already present: cached TTS and keyframes are validated and skipped. Missing assets are generated, secrets are never written to `runs.jsonl`, and FFmpeg absence produces the documented WAV/SRT fallback.

### Near-final audience review (Test 3)

Before a public or final-cut review, run:

```bash
python pipeline/audience_review.py --init
# Replace empty values in audience_reviews.json with consented notes from exactly three viewers
python pipeline/audience_review.py --validate
```

The validator requires three participant records, a participation segment, consent-to-quote, both viewing formats, what worked, what should change, and the storyboard change made. A blank or unvalidated record is not presented as a completed audience test.

---

## 4. Keyframe Generation Infrastructure (Phase 1 Infrastructure)

The keyframe generation infrastructure interfaces with Cloudflare Workers AI using **FLUX.2 klein 4B** (`@cf/black-forest-labs/flux-2-klein-4b`).

### Required Cloudflare Environment Variables
Add your Cloudflare credentials to your `.env` file:
```bash
CLOUDFLARE_ACCOUNT_ID=your_cloudflare_account_id
CLOUDFLARE_API_TOKEN=your_cloudflare_api_token
```

### Prompt Construction Contract
Prompts are built deterministically in strict order:
$$\text{final\_prompt} = \text{style\_block} + \text{character\_description} + \text{image\_prompt}$$
- Characters visible in each shot are dynamically resolved from `storyboard.json` without redundancy.
- Automatic negative constraint (`No text, no watermarks, no subtitles, no captions, no logos...`) is appended to prevent in-image text.
- Center-weighted vertical safe area instructions ensure compatibility with both 16:9 widescreen and 9:16 mobile cropping.

### Keyframe CLI Commands
- **Run Dry-Run (inspect prompts and SHA-256 cache keys without API calls):**
  ```bash
  python pipeline/keyframes.py --dry-run
  ```
- **Generate Single Shot (requires configured credentials):**
  ```bash
  python pipeline/keyframes.py --shot scene_01
  ```
- **Force Regenerate Single Shot (bypasses cache):**
  ```bash
  python pipeline/keyframes.py --shot scene_01 --force
  ```
- **Run Automated Keyframe Tests:**
  ```bash
  python -m pytest tests/test_keyframes.py
  ```

---

## 6. Image-to-Video Generation Workflow (Kaggle Notebook & Wan 2.2 TI2V-5B)

Phase 2 video generation uses **Wan 2.2 TI2V-5B** (`Wan-AI/Wan2.2-TI2V-5B`) running on Kaggle GPU hardware (T4 x2 or single accelerator).

### Step 1: Export Local Keyframes Bundle
Export all 9 production keyframes and canonical `keyframes_manifest.json` into a clean ZIP archive:
```bash
python pipeline/export_kaggle_bundle.py
```
This generates `outputs/kaggle_keyframes_bundle.zip` (~4.2 MB) containing all 9 approved keyframes and motion prompts without exposing local repo files.

### Step 2: Upload to Kaggle Dataset
1. Go to [kaggle.com/datasets](https://www.kaggle.com/datasets) -> Click **New Dataset**.
2. Title it: `the-two-medicines-keyframes`.
3. Upload `outputs/kaggle_keyframes_bundle.zip` and click **Create**.

### Step 3: Run Kaggle Notebook
1. Go to [kaggle.com/code](https://www.kaggle.com/code) -> Click **New Notebook**.
2. Click **File -> Import Notebook** and upload `notebooks/wan_video_generation.ipynb` from this repo.
3. In notebook **Settings** (right sidebar):
   - **Accelerator:** GPU T4 x2 (or GPU P100 / A100 if available)
   - **Internet:** On
4. Click **+ Add Data** -> Select your private dataset `the-two-medicines-keyframes`.
5. Execute notebook cells in sequence:
   - **Section A:** Environment and hardware check
   - **Section B:** Verify mounted keyframes and manifest
   - **Section C:** Clone Wan2.2 repo and install dependencies
   - **Section D:** Download `Wan2.2-TI2V-5B` model weights
   - **Section E & F:** Run generation (start with `RUN_MODE = 'single'` for `shot_01`, then switch to `'all'`)
   - **Section G:** Package and export `the_two_medicines_videos.zip`

### Step 4: End-to-End Kaggle Video Generation Workflow
The repository provides a complete orchestrator CLI (`pipeline.video.kaggle_workflow`) to manage Kaggle dataset packaging, notebook submission, GPU monitoring, and local ingestion:

1. **Validate setup & credentials (zero quota consumed)**:
   ```bash
   python -m pipeline.video.kaggle_workflow validate
   ```
2. **Prepare keyframe bundle & shot manifest**:
   ```bash
   python -m pipeline.video.kaggle_workflow prepare
   ```
3. **Upload private dataset to Kaggle**:
   ```bash
   python -m pipeline.video.kaggle_workflow upload --new
   ```
4. **Push notebook code to Kaggle**:
   ```bash
   python -m pipeline.video.kaggle_workflow push-notebook
   ```
5. **Submit GPU generation run (Explicit GPU execution)**:
   ```bash
   python -m pipeline.video.kaggle_workflow run --shot-id shot_01 --mode single
   ```
6. **Check execution status**:
   ```bash
   python -m pipeline.video.kaggle_workflow status
   ```
7. **Download generated videos, metadata, and telemetry**:
   ```bash
   python -m pipeline.video.kaggle_workflow download
   ```
8. **Import and validate videos locally**:
   ```bash
   python -m pipeline.video.kaggle_workflow import-outputs
   ```
9. **View generation & GPU telemetry report**:
   ```bash
   python -m pipeline.video.kaggle_workflow report
   ```
For comprehensive setup instructions and GPU telemetry details, see [KAGGLE_SETUP.md](file:///c:/project/trp2/week0-1/AI-Content%20Generation/KAGGLE_SETUP.md) and [GPU_USAGE.md](file:///c:/project/trp2/week0-1/AI-Content%20Generation/GPU_USAGE.md).

---

### Step 5: Model-Agnostic Video Generation via Google Colab (Free T4 GPU)
For zero-cost execution on Google Colab Free (NVIDIA Tesla T4 ~14.56 GB VRAM) using **Stable Video Diffusion XT (`stabilityai/stable-video-diffusion-img2vid-xt`)**:

1. **Package inputs locally into ZIP**:
   ```bash
   make colab_bundle
   # Generates outputs/colab_input.zip with manifest, keyframes, and motion prompts
   ```
2. **Open & run the Colab Notebook**:
   - Open [notebooks/video_generation_colab.ipynb](file:///c:/project/trp2/week0-1/AI-Content%20Generation/notebooks/video_generation_colab.ipynb) in Google Colab with a free T4 GPU runtime.
   - Run **Cell Group A** to verify GPU, VRAM, and RAM.
   - Run **Cell Group B** and upload `outputs/colab_input.zip`.
   - Run **Cell Group C & D** to load SVD-XT with `enable_model_cpu_offload()` and `enable_vae_slicing()`.
   - Run **Cell Group E & F** to generate test `shot_01` with deep GPU telemetry.
   - (Optional) Run **Cell Group G** for batch generation.
   - Run **Cell Group H** to download `colab_output.zip`.
3. **Import and validate videos locally**:
   ```bash
   # Place downloaded archive in outputs/colab_output.zip
   make colab_import
   ```
   All validated videos are stored under `assets/video/<scene_id>/<shot_id>.mp4` for immediate assembly into the final cut.


### Generate Candidates (Manual Terminal Command)
When Cloudflare credentials are configured in `.env`, run:
```bash
python pipeline/references.py
```
*(or generate an individual candidate: `python pipeline/references.py --candidate candidate_01`)*

### Expected Output Paths
- `assets/references/character_style/candidates/candidate_01.png` (Weathered Highland Farmer, Seed 51001)
- `assets/references/character_style/candidates/candidate_02.png` (Dignified Village Elder, Seed 51002)
- `assets/references/character_style/candidates/candidate_03.png` (Vulnerable Young Peasant Father, Seed 51003)
- `assets/references/character_style/candidates/candidate_04.png` (Sturdy Highland Laborer, Seed 51004)

### Human Review Guidelines
Open each generated candidate image and evaluate:
1. **Character Recognizability:** Does the face stand out with memorable, dignified features?
2. **Face & Anatomy Quality:** Are eyes, nose, and facial contours clear without synthetic artifacts?
3. **Hand Quality:** Are fingers, palms, and hold positions realistic across angles (critical for the medicine switch)?
4. **Clothing Authenticity:** Does the gabi / netela drape naturally with handwoven cotton texture suitable for 1980s rural Ethiopia?
5. **Consistency across Shots:** Can this visual identity be consistently reproduced across diverse angles and lighting?

*Note: No golden reference is selected automatically. Please review the 4 images and indicate your preferred candidate.*

---

## 5. Soundtrack & Music Generation Workflow (ACE-Step 1.5 on Kaggle GPU)

The music generation pipeline uses **ACE-Step 1.5** running on Kaggle GPU (Dual Tesla T4) to generate 3 controlled soundtrack candidates inspired by traditional Ethiopian acoustic music (krar, masenqo, warm strings, no vocals, ~81 seconds duration).

### Music CLI Workflow Commands:

```bash
# 1. Verify configuration and Kaggle credentials (without credential leaks)
python -m pipeline.music config-check

# 2. Prepare candidate prompts, compute cache keys, and build job manifest
python -m pipeline.music prepare

# 3. Inspect generated job manifest
python -m pipeline.music show-manifest

# 4. Submit notebook execution to Kaggle GPU (T4 x2)
# (Protected against accidental spend: requires explicit --force)
python -m pipeline.music submit --force

# 5. Check Kaggle execution status
python -m pipeline.music status

# 6. Retrieve execution logs from Kaggle
python -m pipeline.music logs

# 7. Download output archive from Kaggle
python -m pipeline.music download

# 8. Unpack, validate audio integrity, and stage candidates
python -m pipeline.music import-results

# 9. Compare candidate audio tracks (duration, sample rate, integrity, checksums)
python -m pipeline.music compare

# 10. Select the winning candidate as the official film soundtrack
python -m pipeline.music select --candidate-id candidate_02 --reason "Warm balanced strings best matching Grandmother memory tone"
```

The selected track is automatically staged to `assets/music/selected/soundtrack.wav` and integrated into the final FFmpeg audio mix with `-14.4 dB` speech ducking.

---

## 6. Prerequisites and FFmpeg Fallback

### System Requirements
- Python 3.10+ (tested on Python 3.14)
- Git

### FFmpeg Installation & Graceful Fallback
Audio mixing and ducking run in **pure Python** (using `wave` and `struct`) with zero binary dependencies.

- **If FFmpeg is NOT installed:** The pipeline gracefully degrades: master mixed audio is written to `outputs/radio_cut_v1_audio.wav` and subtitles to `outputs/radio_cut_v1.en.srt`, logging status `ok_fallback_wav` to `runs.jsonl`. It exits with code 0.
- **If FFmpeg is installed:** The pipeline automatically renders `outputs/radio_cut_v1.mp4` (H.264 + AAC, black canvas with burned-in subtitles inside the vertical safe area), logging status `ok_mp4`.

**To install FFmpeg on your platform:**
- **Windows:** `winget install Gyan.FFmpeg`
- **macOS:** `brew install ffmpeg`
- **Linux:** `sudo apt-get install ffmpeg`

---

## 7. Final Film Assembly & Export Pipeline

The final production stage integrates all generated video clips, Amharic narration, selected soundtrack, burned English subtitles, and closing literacy & AI disclosure end cards into broadcast-ready MP4 deliverables in dual aspect ratios.

```bash
# 1. Inspect timeline manifest and shot allocations
python -m pipeline.assemble timeline

# 2. Render final mixed audio with dialogue ducking and two-pass EBU R128 loudnorm
python -m pipeline.assemble audio

# 3. Render both 16:9 horizontal and 9:16 vertical final films
python -m pipeline.assemble render --aspect both

# 4. Validate output specifications, containers, and audio loudness
python -m pipeline.assemble validate-exports

# 5. Generate visual contact sheets for human review
python -m pipeline.assemble contact-sheet --aspect both
```

### Deliverable Paths:
- **Horizontal (16:9):** `outputs/final/the_two_medicines_horizontal_16x9.mp4`
- **Vertical (9:16):** `outputs/final/the_two_medicines_vertical_9x16.mp4`
- **Quality Review Report:** `outputs/review/assembly_report.json`
- **Contact Sheets:** `outputs/review/horizontal_contact_sheet.jpg` and `vertical_contact_sheet.jpg`
