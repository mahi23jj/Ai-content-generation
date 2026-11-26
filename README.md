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

## 3. Prerequisites and FFmpeg Fallback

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
