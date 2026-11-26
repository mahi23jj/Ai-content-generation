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

## 5. Character Reference Candidates (Father / Ato Wolde)

We have prepared exactly four candidate reference-sheet configurations exploring distinct visual interpretations of the father character in `config/character_candidates.json`.

### Preview Candidates (Dry-Run — No API Calls)
Inspect prompts, seeds, parameters, and cache keys without calling the Cloudflare API:
```bash
python pipeline/references.py --dry-run
```
*(or via Makefile: `make references_dry`)*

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
