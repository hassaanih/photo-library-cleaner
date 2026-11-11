"""Usage: python scripts/clean_photos.py <photo-folder> [--dry-run] [--help for options]"""

import sys
from pathlib import Path

# Allow running as `python scripts/clean_photos.py` from anywhere:
# put the project root (parent of scripts/) on sys.path so `app` is importable.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.cli import main

if __name__ == "__main__":  # required on Windows: analysis runs in worker processes
    sys.exit(main())
