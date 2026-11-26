# Ethical Framework, Cultural Dignity & Compliance: "The Two Medicines" (ሁለቱ መድኃኒቶች)

---

## 1. Consent & Story Ownership Verification

### Story Origin & Living Subject Clearance
- **Historical Campaign Adaptation:** This short film is an adaptation inspired by the collective public awareness radio broadcasts and educational theater produced for the Ethiopian National Literacy Campaign (**Meserete Timihirt / መሠረተ ትምህርት**) during the Derg era (circa 1979–1980s).
- **No Living Subjects or Private Individuals Depicted:** The characters (Ato Wolde, his sick child, the rural pharmacist, and passing villagers) are entirely fictional archetypes created for dramatic cautionary education. No real living person, identifiable deceased individual, real court proceeding, or family private history is portrayed.
- **Story-Owner Consent Statement:** Because this narrative adapts an open public-domain educational awareness motif rather than proprietary intellectual property or private personal accounts, third-party personal consent is not legally or ethically required. Full attribution is given to the historical context of Meserete Timihirt.

---

## 2. Likeness, Voice Cloning & Biometric Safeguards

### Strict Anti-Cloning Commitment
> **"We will not clone anyone's face or voice without consent."**
- **No Voice Cloning:** No real voice actor, public figure, or private citizen was sampled, cloned, or imitated for this production.
- **Provider Stock Voice Identification:** The entire narration track is generated exclusively using the standard Google Gemini TTS provider prebuilt stock voice named **"Charon"** (voice preset: `Charon`, language: `am-ET`).
- **No Facial Likeness Duplication:** Future Phase 2 visual generation prompts use purely synthetic composite character descriptions (e.g., *"weathered Ethiopian highland farmer in his late 30s"*). No prompts reference real living actors, political figures, or identifiable human likenesses.

---

## 3. Model Licensing & Commercial Feasibility

| Model / API Endpoint | Provider | License / Terms of Service | Permitted Use Case in Project |
| :--- | :--- | :--- | :--- |
| **`gemini-2.5-flash-preview-tts`** | Google Cloud / Google AI Studio | Google Generative AI Terms of Service (API Tier) | Permitted for generating synthetic audio narration and content exports. Note deviation from challenge brief (`Gemini 3.8 Flash TTS`) documented in `FAILURES.md`. |
| **Local FFmpeg (Gyan.FFmpeg build)** | Gyan / FFmpeg Community | GNU General Public License (GPL) / LGPL v2.1+ | Local container muxing, black canvas generation, and AAC/H.264 encoding. |
| **JSON Schema Validator (jsonschema)** | Python Software Foundation | MIT License | Open-source reproducible pipeline contract enforcement. |

---

## 4. AI-Generated Content Disclosure & Labelling Plan

To ensure transparent disclosure across all delivery channels:

1. **In-Video Closing End Card:**
   The final shot (`scene_07` / `end_card`) renders the explicit on-screen label:
   > **"Made with AI"** (Amharic: *በአርቴፊሻል ኢንተለጀንስ (AI) የተዘጋጀ*)  
   alongside the educational message: *መሠረተ ትምህርት — ማንበብና መጻፍ ለሕይወት።*

2. **Platform-Level Altered / Synthetic Media Badges:**
   When uploaded to social and streaming platforms, the content will be tagged with native synthetic media disclosure:
   - **YouTube:** Flag *"Altered or synthetic content: Sound or visuals were significantly edited or digitally generated."*
   - **TikTok:** Enable *"AI-generated content"* disclosure toggle prior to publishing.
   - **Instagram / Facebook:** Tag *"Made with AI"* disclosure label.

3. **Provenance & Metadata:**
   The production run log `runs.jsonl` preserves the complete deterministic chain of custody, tracking model names, prompts, audio durations, and timestamps for all generated assets.

## 5. Audience-Research Consent

- Verbal audience feedback is not presented as a testimonial unless the participant gives explicit permission.
- The repository stores participant IDs, audience segment, viewing format, what worked, what should change, and whether quoting is permitted in `audience_reviews.json`.
- `audience_reviews.template.json` is a consent-safe blank template, not evidence that any participant was interviewed.
- Identity, contact details, demographic sensitive data, and credentials must not be added to Git.

## 6. Third-Party Asset and Model Licences

| Asset/model | Licence review status | Project use |
|---|---|---|
| `gemini-2.5-flash-preview-tts` | Google API terms | Synthetic Amharic narration |
| Cloudflare FLUX.2 klein 4B | Cloudflare model documentation/terms | Synthetic keyframes and visual references |
| Wan 2.2 TI2V-5B | Wan repository licence and upstream terms | Open-model video generation |
| Stable Video Diffusion XT | Stability AI model licence/card | Optional Colab image-to-video test |
| ACE-Step 1.5 | Open-model licence reviewed before redistribution | Instrumental soundtrack candidates |
| FFmpeg/Gyan build | GPL/LGPL build terms vary by binary | Optional local encoding |

The project does not assert that all AI-provider output is independently cleared for commercial use. Before publication, confirm the active terms for the exact model, account tier, and destination.
