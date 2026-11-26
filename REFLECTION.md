# Final Report: Reflection and Learning

## 1. Audience

The project was designed for Ethiopian domestic and diaspora families and for international viewers relying on English subtitles. The intended reaction is an emotional trajectory from parental dread to cultural respect, dramatic irony, and a final realization that literacy is life-saving.

## 2. Evidence from Existing Audience Tests

### Radio cut: subtitle readability

Viewer 1, a non-Amharic/English-subtitle viewer, reported that 3-4 lines obscured the frame. The storyboard was changed from monolithic subtitle text to `subtitles_en` arrays, with schema limits of at most 42 characters per line and two lines per cue. A re-test quote states that the cut was clear and progressive. Evidence: `DESIGN.md`, `schema/storyboard.schema.json`, `outputs/radio_cut_v1.en.srt`.

### Amharic continuity

Viewer 2, a native Amharic speaker, reported that the narration felt cut and discontinuous. The narration in `storyboard.json` was revised with contextual grammatical transitions. This change was intended to restore natural oratorical continuity. Evidence: `DESIGN.md`, `storyboard.json`, `runs.jsonl`.

### Near-final Test 3

Test 3 is not claimed as completed. The repository now has `audience_reviews.template.json`, `audience_reviews.json` can be initialized locally, and `pipeline/audience_review.py --validate` requires exactly three complete, consent-safe participant records. This prevents invented feedback while making a third review reproducible.

## 3. Hardest Problem

The hardest persisted problem was character and scene continuity. The project had candidates and keyframes, but the cache key did not include the reference image and scene prompts did not always incorporate Candidate 2 identity. That allowed stale or weakly conditioned outputs to survive. The fix hashes `candidate_02.png` into cache keys, explicitly adds Candidate 2's metadata to father-visible prompts, and validates image dimensions and format.

## 4. Practice That Beat Our Instinct

**Real audio-derived subtitle timing beat fixed storyboard durations.** Planned durations differed from measured narration by -2.43 s to +2.61 s. Reading WAV frame counts in `pipeline/script/export_subtitles.py` removed cumulative drift and is supported by `runs.jsonl` and generated SRT timing.

## 5. Practice That Did Not Work as Intended

**Assuming the Kaggle dual-T4 label meant one unified 32 GB GPU pool did not work.** Kaggle exposed two separate cards; an inference script could leave GPU 1 idle while GPU 0 hit memory limits. The project pivoted to model-agnostic Colab/SVD-XT workflow and documented the queue, memory, and multipart failures in `FAILURES.md`.

## 6. Curiosity Beyond the Floor

- Added a three-participant near-final review validator as a reusable tool.
- Tested an extra Amharic/English delivery dimension: native Amharic continuity and subtitle readability are evaluated separately.
- Benchmarked provider latency and output format across TTS and keyframe stages.
- Compared frontier hosted video services with the open/self-hosted workflow without claiming an unperformed quality test.

## 7. Honest Remaining Work

No claim is made that peak GPU utilization or peak VRAM was recovered for historical Wan, SVD-XT, or ACE-Step runs. No near-final three-person review is counted until real consented records pass the repository validator. No exact GPU cost equivalent is claimed for stages whose runtime and provider neuron usage are unavailable.
