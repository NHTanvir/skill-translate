#!/usr/bin/env python3
"""Zero-install entry point: run the tool straight from the skill folder with no pip install."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from skill_translate.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
