# Makefile for The Two Medicines (ሁለቱ መድኃኒቶች) Phase 1 AI Film Pipeline

.PHONY: all setup validate narration subtitles radio_cut keyframes_dry references_dry test audience_review audience_validate clean

setup:
	python -m pip install -r requirements.txt
	python -c "from pathlib import Path; src=Path('.env.example'); dst=Path('.env'); dst.write_text(src.read_text(encoding='utf-8'), encoding='utf-8') if not dst.exists() else None"

# Default target executes the full Phase 1 pipeline sequentially
all: validate narration subtitles radio_cut test

# Validate storyboard against schema
validate:
	python pipeline/validate.py

# Keyframe dry-run (builds prompts & cache keys without calling Cloudflare API)
keyframes_dry: validate
	python pipeline/keyframes.py --dry-run

# Character reference candidates dry-run (previews 4 father candidate prompts)
references_dry:
	python pipeline/references.py --dry-run

# Generate Amharic TTS narration files using Gemini API
narration: validate
	python pipeline/narration/generate_tts.py

# Export synchronized English subtitles (SRT and WebVTT)
subtitles: validate
	python pipeline/script/export_subtitles.py

# Assemble Phase 1 Radio Cut (pure Python audio mix + black-screen MP4 with subtitles)
radio_cut: validate
	python pipeline/assemble_radio.py

# Run test suite
test:
	python -m pytest tests/

audience_review:
	python pipeline/audience_review.py --init --output audience_reviews.json

audience_validate:
	python pipeline/audience_review.py --validate --output audience_reviews.json

# Export Colab bundle for SVD-XT video generation
colab_bundle:
	python -c "from pipeline.video.colab_bundle import export_colab_bundle; export_colab_bundle()"

# Import Colab output archive
colab_import:
	python -c "from pipeline.video.colab_bundle import import_colab_outputs; import pathlib; import_colab_outputs(pathlib.Path('outputs/colab_output.zip'))"

# Remove temporary artifacts and cache
clean:
	python -c "import shutil, pathlib; [shutil.rmtree(p) for p in pathlib.Path('.').glob('**/__pycache__')]; [shutil.rmtree(p) for p in pathlib.Path('.').glob('**/.pytest_cache')]"
