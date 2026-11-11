# DocuVision AI: Photo Library Cleaner (offline)

Finds duplicate and unwanted photos in a folder (for example a Google Photos export or a
phone backup), asks you about each one, and moves the ones you approve to the Recycle Bin.
Everything runs locally; no photos leave your computer.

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

```
python scripts/clean_photos.py "D:\Photos" --dry-run   # list findings, change nothing
python scripts/clean_photos.py "D:\Photos"             # review and delete
```

For each group you answer:

- `d` delete the photos marked `delete`
- `k` keep everything (you won't be asked about this group again)
- `v` view the group side by side
- `s` skip for now, `q` quit
- or type the numbers to keep, e.g. `1 3`, to delete the rest

Deleted files go to the Recycle Bin, and a list is written to
`~/.docuvision/logs/deleted_<date>.tsv`. Analysis results are cached in `~/.docuvision`,
so re-running on the same folder is fast.

Useful options (`--help` for all): `--no-similar`, `--no-quality`, `--no-documents`,
`--blur-threshold 40` (flag fewer photos as blurry), `--similar-seconds 5`, `--ask-again`.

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
