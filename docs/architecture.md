# Architecture

- `scripts/clean_photos.py`: entry point, calls `app.cli.main`
- `app/cli.py`: argument parsing, interactive review, deletion to the Recycle Bin, deletion log
- `app/analyzer.py`: parallel scanning, duplicate / similar-shot grouping (union-find over
  pHash distance, exact SHA-256 matches and a time window), keeper choice, single-photo flags
- `app/store.py`: SQLite in `~/.docuvision`: per-photo analysis cache and remembered "keep" decisions
- `app/pipeline/`
  - `connectors.py`: file discovery, HEIC support, Google Takeout JSON files
  - `photo.py`: per-photo analysis (metadata, hashes, quality, OCR word count)
  - `hashing.py`: SHA-256, pHash, vectorised close-pair search
  - `quality.py`: sharpness and exposure
  - `screenshots.py`: screenshot heuristics
  - `ocr.py`: document-photo detection with Tesseract
