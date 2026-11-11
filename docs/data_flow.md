# Data Flow

1. List image files in the folder (recursively)
2. Analyse each photo in parallel, or reuse the cached result if the file is unchanged:
   SHA-256, pHash, size, date (EXIF or Takeout JSON), camera, sharpness, brightness, OCR word count
3. Group exact copies, near-duplicates and similar shots; pick a keeper for each group
4. Flag remaining photos that are screenshots, blurry, too dark/bright or documents
5. Drop findings you previously chose to keep
6. Review each finding in the web UI or terminal; move approved photos (and their Takeout JSON files) to the Recycle Bin
7. Log deleted files to `~/.docuvision/logs/`
