# Photo Library Cleaner

An offline tool that finds duplicate and unwanted photos in a folder, shows them to you side
by side, and moves only the ones you approve to the Recycle Bin. It has a local web UI and a
command-line mode. Photos are never uploaded anywhere.

![Scan screen](docs/screenshots/scan.png)

## The problem

Phone backups and Google Takeout exports pile up exact copies, resized re-uploads, burst
shots, screenshots and blurry or dark pictures. Finding them by hand across thousands of
files is slow. Deleting them automatically is risky, because a wrong guess loses a photo.

This tool does the finding automatically and leaves every delete decision to you. It
suggests which copy to keep, and anything it deletes can be restored.

## Features

| Finds | How |
|---|---|
| Exact copies | Identical file contents (SHA-256) |
| Near-duplicates | Same picture resized or re-saved (64-bit perceptual hash, ≤ 6 bits apart) |
| Similar / burst shots | Taken within 10 s of each other and look alike (≤ 20 bits apart) |
| Screenshots | File or folder name, or a PNG with no camera info and a screen-shaped aspect ratio |
| Blurry, too dark, overexposed | Sharpness (variance of the Laplacian) and brightness percentiles |
| Photos of documents | Receipts and paperwork, by number of words found with OCR (needs Tesseract) |

It also:

- **Suggests a keeper** for each group: the largest image, then the sharpest, then the one
  whose name isn't a copy like `IMG_1(1).jpg`. For burst shots the sharpest one wins.
- **Reads HEIC/HEIF** (iPhone) photos via `pillow-heif`, and respects EXIF orientation.
- **Dates photos** from EXIF, or from Google Takeout `.json` files when EXIF has no date.
- **Caches the analysis** in a local SQLite database, so scanning the same folder again only
  analyses new or changed files.
- **Remembers "keep" decisions**, so photos you chose to keep don't come up again.
- **Analyses photos in parallel** across CPU cores.

![Review screen](docs/screenshots/review.png)

![Delete confirmation](docs/screenshots/confirm.png)

![Blurry and dark photos, flagged but never pre-selected](docs/screenshots/quality.png)

_Screenshots use generated sample images, not real photos._

## Architecture

```mermaid
flowchart LR
    UI["Web UI<br/>(HTML/CSS/JS)"] -- "token-checked<br/>JSON API" --> Server["FastAPI server<br/>app/web/server.py"]
    CLI["Command line<br/>app/cli.py"] --> Analyzer
    Server --> Analyzer["Analyzer<br/>app/analyzer.py"]
    Analyzer -- "worker processes" --> Pipeline["Per-photo analysis<br/>app/pipeline/<br/>hashes · EXIF · quality · OCR"]
    Analyzer <--> Store[("SQLite cache +<br/>keep decisions<br/>~/.docuvision")]
    Server --> Actions["Delete action<br/>app/actions.py"]
    CLI --> Actions
    Actions --> Trash["Recycle Bin<br/>(send2trash)"]
    Actions --> Log["Deletion log (.tsv)"]
```

1. **List** image files in the folder, recursively.
2. **Analyse** each photo in a process pool, or reuse the cached result if its path, size and
   modification time are unchanged: SHA-256, pHash, dimensions, date, camera, sharpness,
   brightness and an optional OCR word count.
3. **Group** exact copies, near-duplicates and similar shots, and choose a keeper for each group.
4. **Flag** the remaining photos that are screenshots, blurry, too dark or bright, or documents.
5. **Hide** findings you chose to keep on an earlier run.
6. **Review** the findings in the web UI or terminal. Approved photos go to the Recycle Bin.

See [docs/architecture.md](docs/architecture.md) for a file-by-file map.

## Key design decisions

- **A local folder instead of a Google Photos integration.** The Google Photos API doesn't
  let an app read a whole library or delete photos, so the tool works on a Takeout export or
  a phone-backup folder. Takeout's `.json` sidecar files are used for dates and are trashed
  along with their photo.
- **Two hashes, merged with union-find.** SHA-256 catches byte-identical copies, and a
  perceptual hash catches resized or re-encoded ones. Matching pairs are merged into groups
  with a union-find, so chains of near-duplicates end up in one group.
- **A time window for the loose threshold.** A 20-bit pHash threshold would match unrelated
  photos across a whole library. It is only applied to photos taken within 10 seconds of each
  other, which is what burst shots look like.
- **Pairwise comparison with bounded memory.** pHash comparison is vectorised with NumPy one
  row at a time, so memory stays linear in the number of photos. Time is still quadratic.
- **Fast analysis.** Photos are decoded at reduced size (JPEG draft mode) and analysed on a
  1024 px copy. OCR is skipped for screenshots, which are flagged anyway.
- **Cautious defaults.** Only the extra copies in duplicate and similar groups are
  pre-selected. Screenshots and blurry, dark or document photos are flagged but never
  pre-selected.
- **One delete path for both interfaces.** The CLI and the web UI share `app/actions.py`.
  The trash function is injected, so tests run the full delete flow without touching the
  real Recycle Bin.
- **No front-end build step.** The UI is plain HTML, CSS and JavaScript served by FastAPI.

## Setup

Requires Python 3.10 or newer and NumPy 2.0 or newer. Tested with Python 3.14.

```
git clone https://github.com/hassaanih/photo-library-cleaner.git
cd photo-library-cleaner
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
```

Optional, for document detection: install [Tesseract OCR](https://github.com/tesseract-ocr/tesseract)
(Windows builds: https://github.com/UB-Mannheim/tesseract/wiki). Without it, that check is
skipped and the app tells you so.

## Usage

### Web UI (recommended)

On Windows, double-click **`Start Photo Cleaner.bat`**. It uses `venv` if present. Or run:

```
python scripts/start_ui.py [--port 8765] [--no-browser]
```

It opens in your browser at `http://127.0.0.1:8765`, or the next free port. Keep the console
window open while you use it.

1. **Choose a folder** (type a path or use *Browse…*), pick what to look for, then *Scan photos*.
2. **Review.** Each duplicate or similar group shows the suggested keeper marked *KEEP*, and
   the other copies are pre-selected for deletion. Use *Select all* per section or tick photos
   one by one. Click a photo to see it full size (← → to move, Space to select).
3. **Delete** a single group, or everything selected at once, after a confirmation.
4. **Keep** a group or photo to hide it from future scans.

### Command line

```
python scripts/clean_photos.py "D:\Photos" --dry-run   # list findings, change nothing
python scripts/clean_photos.py "D:\Photos"             # review and delete, one prompt per finding
```

At each prompt: `d` deletes the photos marked `delete`, `k` keeps all, `v` shows a
side-by-side contact sheet, `s` skips, `q` quits, or type the numbers to keep (e.g. `1 3`).
Options include `--no-similar`, `--no-quality`, `--no-documents`, `--blur-threshold`,
`--similar-seconds`, `--near-threshold`, `--ask-again`, `--workers` and `--state-dir`.
See `--help`.

## Safety behaviour

**Deleting files**

- Nothing is deleted without your explicit approval: a confirmation dialog in the UI, or a
  prompt per finding in the CLI. `--dry-run` only lists findings.
- Files are moved to the Recycle Bin (or the OS trash) with `send2trash`, never permanently
  deleted, so they can be restored.
- Every deleted file is logged with a timestamp and reason to
  `~/.docuvision/logs/deleted_<date>.tsv`.
- The UI confirmation lists what will be removed and its total size. It warns when every
  photo in a group is selected, which would leave no copy in the folder.
- Unreadable or corrupt files are reported and skipped. They don't stop the scan.

**The local web server**

- It listens on `127.0.0.1` only.
- Every `/api/` request must carry a random token created at each launch. The token is
  compared in constant time.
- Requests whose `Host` header isn't `127.0.0.1` or `localhost` are rejected, which blocks
  DNS-rebinding attacks from other websites open in your browser.
- Delete, preview and reveal requests only accept photos found by the current scan. Any
  other path on disk is refused.
- The auto-generated API docs (`/docs`, `/openapi.json`) are disabled.

**Limits**

- Deleting a local file does **not** remove it from Google Photos. Use the deletion log to
  remove the same photos there, or clean the folder before uploading it.
- Similar-shot grouping needs a capture date (EXIF or Takeout JSON). Photos without one are
  only matched as exact or near-duplicates.
- The analysis cache and keep decisions are stored in `~/.docuvision` (`docuvision.db`).
  Delete that folder to reset them.

## Tests

```
pip install -r requirements.txt
python -m pytest
```

The tests generate their own images in temporary folders. They cover grouping and keeper
choice, the quality checks, the cache, the CLI review loop and dry run, and the web API:
token and host checks, the scan → delete → keep flow, and the refusal of paths outside the
scan.

## License

MIT, see [LICENSE](LICENSE).
