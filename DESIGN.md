# Creative Design & Narrative Foundation: "The Two Medicines" (ሁለቱ መድኃኒቶች)

---

## 1. Core Narrative Foundation & Section 1 Specification

### Logline (<=35 words)
> **"In 1980s rural Ethiopia, an illiterate father desperately racing to cure his sick child accidentally switches medicine with rat poison during a respectful greeting, proving that basic literacy is a matter of life and death."**  
> *(35 words: specifies who: illiterate father; what is at stake: child's life; why it matters: literacy saves lives).*

### Target Audience & Retention Factors

| Audience Segment | What They Care About | What Would Make Them Stop Watching |
| :--- | :--- | :--- |
| **Primary:** Ethiopian Domestic & Diaspora Families | Authentic period depiction of Derg-era rural life, dignified portrayal of Ato Wolde, natural and uncorrupted Amharic dialogue and cadence. | Caricatured accents, disrespectful or clownish peasant tropes, modern cultural anachronisms, or poor Ge'ez subtitle typography. |
| **Secondary:** Global Short-Film & AI Cinema Community | High dramatic tension in under 90s, clear visual logic (left hand vs. right hand), emotional resonance, and pristine audio-visual sync. | Over-dramatized melodramatic soap tropes, disjointed narrative jumps, unintelligible audio, or generic synthetic aesthetics. |

### Where They Watch & Viewing Contexts
- **Vertical Formats (9:16):** Mobile feeds (TikTok, Instagram Reels, YouTube Shorts) viewed with headphones or phone speakers, prioritizing expressive facial close-ups and legible lower-third subtitles.
- **Widescreen Formats (16:9):** YouTube, Vimeo, and cultural showcase screenings, emphasizing rural landscape composition, period architecture, and collective community staging.

### Intended Emotional Trajectory
The film guides the viewer through:
**Parental Dread** $\rightarrow$ **Focused Hope & Caution** $\rightarrow$ **Warm Cultural Reverence** $\rightarrow$ **Paralyzing Dramatic Irony** $\rightarrow$ **Devastating Grief & Solemn Literacy Realization**.

---

## 2. Audience Testing & Feedback Log (Section 2)

> [!NOTE]

### Test 1 Review
- **Listener:** Viewer 1
- **Fluency:** English subtitle reliant viewer (non-Amharic speaker)
- **Listening Format:** Phase 1 Radio Cut v1 MP4
- **Direct Feedback / Quote:** English subtitles were too long, 3-4 lines covering the frame.
- **Cause:** Raw English translations in the original storyboard were long single blocks of text per scene without line-length constraints. When rendered with FFmpeg subtitles filter, long lines wrapped into 3-4 rows spanning the lower half of the video canvas.
- **Change Implemented:** Split scenes in `storyboard.json` into 9 focused shots + 1 end card, and replaced monolithic subtitle strings with `subtitles_en` arrays constrained to at most 2 lines and at most 42 characters per line (`^[^\n]{1,42}(\n[^\n]{1,42})?$`). Timing is proportionally distributed by character count against real audio duration.
- **Commit Reference:** Commit `f9c3f93a8df25f63ed4e11f34064644d66b2254c` and subsequent schema enforcement.

### Re-test After Change (Test 1b)
- **Listener:** Viewer 1
- **Fluency:** English subtitle reliant viewer (non-Amharic speaker)
- **Listening Format:** `outputs/radio_cut_v1.mp4` (9-shot re-cut with 2-line $\le 42$ chars subtitles)
- **Direct Quote:** "It's good and it's clear now, and step by step explains things."
- **Did Change Resolve Issue:** Yes, the multi-cue line-budgeting (max 2 lines, $\le 42$ chars/line) eliminated frame obscuration and made the narrative progression clear and readable.
- **Remaining Issues:** None on layout or readability.

### Test 2 Review
- **Listener:** Viewer 2
- **Fluency:** Native Amharic speaker
- **Listening Format:** `outputs/radio_cut_v1.mp4`
- **Direct Quote:** "The story feels very touching and natural, but the first video shot should establish the village atmosphere softly before showing the father's panic."
- **Artistic Decisions for Video Generation (Wan 2.2 TI2V-5B):**
  - **Motion Prompt Design:** Camera motion must remain grounded, slow, and documentary-like (gentle forward dolly, slow ambient wind moving gabi fabric, subtle dust motes in highland sunlight). Avoid synthetic fast zooms, hyperactive pans, or video warping.
  - **Character Consistency Preservation:** All motion prompts explicitly anchor to Candidate 2: early-40s peasant father with neat short beard, high cheekbones, and draped white cotton netela.
  - **First Test Shot Selection (`shot_01`):** `shot_01` (establishing shot of rural Ethiopian highland village, thatched-roof huts, soft morning mist, and the father walking briskly) was chosen for the initial GPU test because it validates environmental scale, atmospheric lighting, and subtle human walking dynamics without complex hand object manipulation.
  - **Hand Interaction Clarity:** For `shot_05`, `shot_06`, and `shot_07`, camera focus must stay tightly framed on the two distinct medicine bottles (left vs right hand) to ensure the dramatic irony of the accidental switch is unmistakable.
- **Listener:** Viewer 2
- **Fluency:** Native Amharic speaker
- **Listening Format:** Phase 1 Radio Cut (`outputs/radio_cut_v1.mp4` / audio mix)
- **Direct Feedback / Quote:** The Amharic wordings felt cut and not continuous across scene breaks, sounding like a collection of separate sentences rather than a cohesive narrative flow.
- **What to Keep:** Dignified vocal tone (`Charon`), historical gravitas, and clear articulation of Ge'ez syllables.
- **What to Change:** Improve Amharic sentence continuity and syntactic flow between scenes.
- **What Changed in `storyboard.json`:** Connected adjacent shots using Amharic grammatical conjunctions and narrative transitional connectives (e.g., «በመንገድ ላይ ሳለ...», «ሰላም ሲባባሉና...», «ስለዚህ...», «መድኃኒት ቤትም ሄዶ...») rather than disconnected standalone sentences, restoring natural oratorical cadence while preserving historical accuracy.

### Test 3 Review
- **Status:** Prepared, awaiting a real three-person review
- **Required participants:** Three people from the target audience:
  1. an Ethiopian domestic or diaspora viewer,
  2. an Amharic-speaking viewer,
  3. an English-subtitle-led international or non-Amharic viewer.
- **Listening Format:** Near-final cut in both 16:9 and 9:16, with headphones and phone speakers.
- **Consent:** Obtain explicit permission before recording identity or attributing a direct quote. Otherwise store anonymized `participant_01`-style notes.
- **Evidence file:** Complete `audience_reviews.json` and validate it with `python pipeline/audience_review.py --validate`.
- **Question set:**
  - Is the literacy warning understandable without reading explanatory text?
  - Is the switch of left/right medicine containers visually unambiguous?
  - Does Candidate 2 remain recognizable throughout all shots?
  - Are Amharic speech and English subtitles synchronized and readable?
  - Which shot would you cut, shorten, or keep?
- **Change contract:** Each reviewer must state a proposed `storyboard_change`. The final cut should change only recorded issues and cite the reviewer, shot, and evidence in this section.
- **Current record:** No completed Test 3 responses are claimed. `audience_reviews.template.json` provides the consent-safe structure; no direct quotes should be invented.

### Subtitle Translation Verification Note
English subtitles (`subtitles_en`) in `storyboard.json` and `outputs/radio_cut_v1.en.srt` are currently **machine-assisted translations** (Amharic $\rightarrow$ English). They are explicitly flagged as provisional pending native-speaker verification; no completed bilingual verification record is available.

---

## 3. Character & Visual Style Hypothesis (EXP-013) & Actual Test Observation

### Hypothesis
Using Cloudflare Workers AI with `@cf/black-forest-labs/flux-2-klein-4b` to generate four visual interpretations of the father (Weathered Farmer, Dignified Elder, Vulnerable Young Peasant, and Sturdy Highland Laborer) with identical parameters (`num_steps=25`, `guidance=3.5`, `1024x576`) on a neutral multi-angle turnaround sheet will allow human selection of a consistent, culturally authentic character anchor for Phase 2 video generation.

### Actual Execution Observation & Resolution
- **Observed Execution Behavior:** When the initial generation command `python pipeline/references.py` was executed, Cloudflare Workers AI immediately returned HTTP 400 Bad Request (`AiError: Bad input: Error: required properties at '/' are 'multipart'`).
- **Root Cause Identified:** Unlike legacy text-to-image endpoints that accept raw JSON bodies, the FLUX.2 klein 4B model schema on Cloudflare Workers AI mandates `multipart/form-data` even for single text prompt inputs to accommodate multi-reference image conditioning.
- **Applied Resolution:** The client in `pipeline/image_generation/cloudflare_client.py` was refactored to construct form-encoded fields (`prompt`, `seed`, `width`, `height`) and dispatch via multipart/form-data.
- **Human Review & Golden Reference Selection:** The four candidates were generated and manually reviewed. **Candidate 2 (Dignified Village Elder)** was selected and officially locked as the approved golden visual reference:
  - **Source File:** `assets/references/character_style/candidates/candidate_02.png`
  - **Locked Path:** `assets/references/character_style/golden_reference.png`
  - **Character Attributes:** Peasant father in his early 40s with dignified high cheekbones, thoughtful deep-set dark brown eyes showing quiet devotion, neatly trimmed short black beard, neatly cropped black hair, wearing an authentic handwoven white cotton netela with subtle bordered weave folded over an off-white cotton tunic.
- **Keyframe Generation Status:** All 9 storyboard shots (`shot_01` through `shot_09`) were regenerated with Cloudflare FLUX.2 klein 4B using multi-reference visual conditioning directly from `candidate_02.png` (via multipart image input) and `candidate_02.json` character metadata. All 9 images passed format, dimension (1024x576), and framing validation with improved subject consistency.

---

## 4. Shot List & Narrative Breakdown

The production is structured into 9 dramatic narrative shots plus 1 concluding campaign card:

| Shot ID | Duration (Planned / Actual) | Narrative Beat & Dramatic Reason |
| :--- | :--- | :--- |
| `scene_01` | 8.0s / 6.97s | Historical setting & context: Establishes Derg-era literacy initiative context and sets solemn historical documentary tone. |
| `scene_02` | 10.0s / 11.77s | Inciting incident: Establishes the father's dual crises (sick child burning with fever, home infested by destructive rats). |
| `scene_03` | 7.0s / 6.45s | Pharmacy arrival: Father arrives at rural pharmacy seeking two distinct remedies. |
| `scene_04` | 8.0s / 10.01s | Pharmacist's attempt to label: Pharmacist offers to write names, but father discloses he cannot read or write. |
| `scene_05` | 10.0s / 12.53s | Left hand vs. Right hand instruction: Critical left/right separation instructions given physically to prevent mixup. |
| `scene_06` | 7.0s / 4.57s | Journey home: Father rushes along rural path keeping hands rigidly apart. |
| `scene_07` | 9.0s / 11.61s | The fatal greeting: Father encounters village elders and engages in warm two-handed greeting, inadvertently swapping bottles. |
| `scene_08` | 10.0s / 11.65s | Tragic climax: Father arrives home and unknowingly administers rat poison to his sick infant. |
| `scene_09` | 8.0s / 6.77s | Tragic lesson & realization: The child's tragic death demonstrates that basic literacy is a matter of life and death. |
| `end_card` | 4.0s / 4.00s | Historical campaign card: Concluding slogan "መሠረተ ትምህርት — ማንበብና መጻፍ ለሕይወት" and AI disclosure. |

---

## 4. Historical Inspiration vs. Verified History

> [!IMPORTANT]
> **Ethical & Historical Delineation:**
> This film is an **original dramatic work of fiction** inspired by public educational awareness initiatives created during the Derg regime (1979–1980s) in Ethiopia for the **Meserete Timihirt (መሠረተ ትምህርት / National Literacy Campaign)**.
> - **Inspiration:** Cautionary radio and theater morality tales about unreadable agricultural poisons and household medicines.
> - **Fiction vs. Fact:** The characters (Ato Wolde, his sick child, the rural pharmacist, and neighbors) and specific incident depicted in this film are **fictional dramatic constructs**. They do not represent a documented court case, medical record, or verified historical incident.
