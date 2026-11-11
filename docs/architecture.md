# Architecture

- `scripts/start_ui.py` / `Start Photo Cleaner.bat`: starts the web UI (uvicorn on 127.0.0.1, opens the browser)
- `app/web/server.py`: FastAPI app: scan in a background thread, findings/thumbnail/photo
  endpoints, delete/keep actions; per-launch token + Host check guard every API call
- `app/web/static/`: the single-page UI (plain HTML/CSS/JS, no build step)
- `scripts/clean_photos.py`: command-line entry point, calls `app.cli.main`
- `app/cli.py`: argument parsing and the interactive terminal review
- `app/actions.py`: moving a photo (and its Takeout JSON) to the Recycle Bin and logging it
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
