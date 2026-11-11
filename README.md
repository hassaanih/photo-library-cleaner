# DocuVision AI: Photo Library Cleaner (offline)

Finds duplicate and unwanted photos in a folder (for example a Google Photos export or a
phone backup), shows them to you side by side, and moves the ones you approve to the
Recycle Bin. Everything runs locally; no photos leave your computer.

## What it finds

| Kind | How |
|---|---|
| Exact copies | Identical file contents (SHA-256) |
| Near-duplicates | Same picture resized or re-saved (perceptual hash) |
| Similar / burst shots | Taken within 10 s of each other and look alike; the sharpest is kept |
| Screenshots | File name, or a PNG with no camera info and a screen-shaped size |
| Blurry, too dark, overexposed | Sharpness (Laplacian variance) and brightness |
| Photos of documents | Receipts and paperwork, by amount of text found with OCR (needs Tesseract) |

For each duplicate group it suggests a photo to keep: the largest, then the sharpest, then
the one whose name isn't a copy like `IMG_1(1).jpg`.

## Setup

```
pip install -r requirements.txt
```

Optional, for document detection: install Tesseract OCR
(Windows: https://github.com/UB-Mannheim/tesseract/wiki). Without it that check is skipped.

## Usage

### The app (recommended)

Double-click **`Start Photo Cleaner.bat`**, or run:

```
python scripts/start_ui.py
```

It opens in your browser at `http://127.0.0.1:8765`. Keep the console window open while you use it.

1. **Choose a folder** with *Browse…* and pick what to look for, then *Scan photos*.
2. **Review.** Duplicate and similar groups show the suggested keeper (green, *KEEP*); the
   other copies are pre-selected for deletion (red). Screenshots, blurry/dark photos and
   documents are never pre-selected; use *Select all* per section or tick them one by one.
   Click a photo to see it full size (← → to move, Space to select).
3. **Delete** a single group, or everything selected at once. A confirmation shows what will
   go and warns if every copy of a picture is selected.
4. **Keep** a group or photo to hide it from future scans.

The app only listens on this computer (127.0.0.1) and every request needs a random key
created at launch, so other websites can't control it.

### Command line

```
python scripts/clean_photos.py "D:\Photos" --dry-run   # list findings, change nothing
python scripts/clean_photos.py "D:\Photos"             # review and delete, one prompt per finding
```

At each prompt: `d` delete the photos marked `delete`, `k` keep all, `v` view side by side,
`s` skip, `q` quit, or type the numbers to keep (e.g. `1 3`). See `--help` for options such as
`--no-similar`, `--no-quality`, `--blur-threshold 40` and `--ask-again`.

### Shared by both

Deleted files go to the Recycle Bin, and a list is written to
`~/.docuvision/logs/deleted_<date>.tsv`. Analysis results are cached in `~/.docuvision`,
so scanning the same folder again is fast, and photos you chose to keep aren't shown again.

## Google Photos

Google's API doesn't let apps read your whole library or delete photos, so this tool works
on a local folder, such as a Google Takeout export (takeout.google.com) or the folder your phone backs up from.
**Deleting a local file does not remove it from Google Photos.** Use the deleted-files list to
remove the same photos in Google Photos, or clean the folder before uploading it.
Takeout's `.json` metadata files are used for photo dates and are deleted along with their photo.

## Tests

```
python -m pytest
```
