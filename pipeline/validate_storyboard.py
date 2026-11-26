"""Backward-compatible wrapper for pipeline.validate."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.validate import load_json, main, validate_or_exit, validate_storyboard

if __name__ == "__main__":
    sys.exit(main())
