"""Interactive photo cleaner: scan a folder, then ask about each duplicate group or unwanted
photo before moving anything to the Recycle Bin."""

import argparse
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.analyzer import Finding, Settings, analyze, scan
from app.pipeline import ocr
from app.pipeline.connectors import list_images, register_heif_support, sidecar_paths
from app.pipeline.photo import PhotoInfo
from app.store import DEFAULT_STATE_DIR, Store

KIND_TITLES = {
    "duplicates": "Duplicates",
    "similar": "Similar shots",
    "single": "Unwanted photo",
}


# --- formatting --------------------------------------------------------------


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def describe(p: PhotoInfo, root: Path) -> str:
    try:
        name = str(Path(p.path).relative_to(root))
    except ValueError:
        name = p.path
    when = datetime.fromtimestamp(p.taken_at).strftime("%Y-%m-%d %H:%M:%S") if p.taken_at else "date unknown"
    return f"{name}  |  {p.width}x{p.height}  {human_size(p.size_bytes)}  {when}  sharpness {p.sharpness:.0f}"


# --- viewing -----------------------------------------------------------------


def open_file(path: str) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", path], check=False)
    else:
        subprocess.run(["xdg-open", path], check=False)


def contact_sheet(photos: list[PhotoInfo], marks: list[str], thumb: int = 360) -> str:
    """Side-by-side thumbnails labelled with their numbers, saved to a temp JPEG."""
    cols = min(len(photos), 4)
    rows = -(-len(photos) // cols)
    label_h = 40
    font = ImageFont.load_default(size=24)
    sheet = Image.new("RGB", (cols * thumb, rows * (thumb + label_h)), "white")
    draw = ImageDraw.Draw(sheet)
    for idx, (p, mark) in enumerate(zip(photos, marks)):
        x, y = (idx % cols) * thumb, (idx // cols) * (thumb + label_h)
        try:
            with Image.open(p.path) as img:
                img.draft("RGB", (thumb * 2, thumb * 2))
                img = ImageOps.exif_transpose(img).convert("RGB")
                img.thumbnail((thumb - 8, thumb - 8))
                sheet.paste(img, (x + (thumb - img.width) // 2, y + (thumb - img.height) // 2))
        except Exception:
            draw.text((x + 10, y + thumb // 2), "cannot preview", fill="red", font=font)
        color = "green" if mark == "KEEP" else "red"
        draw.text((x + 10, y + thumb + 6), f"{idx + 1}. {mark}", fill=color, font=font)
    fd, out = tempfile.mkstemp(prefix="docuvision_", suffix=".jpg")
    os.close(fd)
    sheet.save(out, quality=85)
    return out


# --- answers -----------------------------------------------------------------


def parse_group_answer(answer: str, count: int) -> tuple[str, set[int]]:
    """Returns (action, keep_indices). Actions: delete, keep_all, view, skip, quit, invalid.

    Typing numbers (e.g. "1 3") means: keep those photos, delete the rest of the group.
    """
    a = answer.strip().lower()
    if a in ("d", "k", "v", "s", "q"):
        return {"d": "delete", "k": "keep_all", "v": "view", "s": "skip", "q": "quit"}[a], set()
    try:
        keep = {int(x) - 1 for x in a.replace(",", " ").split()}
    except ValueError:
        return "invalid", set()
    if not keep or any(i < 0 or i >= count for i in keep):
        return "invalid", set()
    return ("keep_all" if len(keep) == count else "delete"), keep


def parse_single_answer(answer: str) -> str:
    return {"d": "delete", "k": "keep_all", "v": "view", "s": "skip", "q": "quit"}.get(answer.strip().lower(), "invalid")


# --- review loop -------------------------------------------------------------


class Reviewer:
    def __init__(
        self,
        root: Path,
        store: Optional[Store],
        log_path: Path,
        ask: Callable[[str], str] = input,
        trash: Optional[Callable[[str], None]] = None,
        viewer: Callable[[str], None] = open_file,
    ):
        self.root = root
        self.store = store
        self.log_path = log_path
        self.ask = ask
        self.viewer = viewer
        if trash is None:
            from send2trash import send2trash

            trash = send2trash
        self.trash = trash
        self.deleted: set[str] = set()
        self.freed = 0

    def _delete(self, p: PhotoInfo, reason: str) -> None:
        try:
            self.trash(p.path)
        except Exception as exc:
            print(f"    ! could not delete {p.path}: {exc}")
            return
        for sidecar in sidecar_paths(p.path):  # Takeout .json metadata belongs to the photo
            try:
                self.trash(str(sidecar))
            except Exception:
                pass
        self.deleted.add(p.path)
        self.freed += p.size_bytes
        if self.store:
            self.store.forget_photo(p.path)
        with open(self.log_path, "a", encoding="utf-8") as log:
            log.write(f"{datetime.now().isoformat(timespec='seconds')}\t{reason}\t{p.path}\n")
        print(f"    deleted {Path(p.path).name}")

    def review(self, findings: list[Finding]) -> bool:
        """Walks through findings. Returns False if the user quit early."""
        total = len(findings)
        for n, f in enumerate(findings, start=1):
            f.photos = [p for p in f.photos if p.path not in self.deleted and os.path.exists(p.path)]
            if (f.kind == "single" and not f.photos) or (f.kind != "single" and len(f.photos) < 2):
                continue
            print(f"\n[{n}/{total}] {KIND_TITLES[f.kind]}")
            handler = self._review_single if f.kind == "single" else self._review_group
            if not handler(f):
                return False
        return True

    def _review_group(self, f: Finding) -> bool:
        marks = ["delete" if p.path in f.delete else "KEEP" for p in f.photos]
        for i, (p, mark) in enumerate(zip(f.photos, marks), start=1):
            why = f"  <- {f.reasons[p.path]}" if p.path in f.reasons else ""
            print(f"  {i}. {mark:<6} {describe(p, self.root)}{why}")
        prompt = "  [d] delete the photos marked 'delete'  [k] keep all  [v] view  [s] skip  [q] quit\n  or type the numbers to keep (e.g. 1 3): "
        while True:
            action, keep = parse_group_answer(self.ask(prompt), len(f.photos))
            if action == "view":
                self.viewer(contact_sheet(f.photos, marks))
            elif action == "delete":
                targets = [p for i, p in enumerate(f.photos) if (i not in keep if keep else p.path in f.delete)]
                for p in targets:
                    self._delete(p, f.reasons.get(p.path, KIND_TITLES[f.kind].lower()))
                return True
            elif action == "keep_all":
                if self.store:
                    self.store.remember_kept(f.key)
                print("    kept all (won't ask about this group again)")
                return True
            elif action == "skip":
                return True
            elif action == "quit":
                return False
            else:
                print("    Please answer d, k, v, s, q, or the numbers of the photos to keep.")

    def _review_single(self, f: Finding) -> bool:
        p = f.photos[0]
        print(f"  {describe(p, self.root)}\n  reason: {f.reasons[p.path]}")
        while True:
            action = parse_single_answer(self.ask("  [d] delete  [k] keep  [v] view  [s] skip  [q] quit: "))
            if action == "view":
                self.viewer(p.path)
            elif action == "delete":
                self._delete(p, f.reasons[p.path])
                return True
            elif action == "keep_all":
                if self.store:
                    self.store.remember_kept(f.key)
                print("    kept (won't ask about this photo again)")
                return True
            elif action == "skip":
                return True
            elif action == "quit":
                return False
            else:
                print("    Please answer d, k, v, s or q.")


# --- entry point -------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    s = Settings()
    ap = argparse.ArgumentParser(
        description="Find duplicate and unwanted photos in a folder and delete them (to the Recycle Bin) after asking you."
    )
    ap.add_argument("folder", help="folder of photos to clean (searched recursively)")
    ap.add_argument("--dry-run", action="store_true", help="only list what would be flagged; ask nothing, delete nothing")
    ap.add_argument("--no-documents", action="store_true", help="skip OCR-based detection of document photos")
    ap.add_argument("--no-similar", action="store_true", help="don't group similar/burst shots, only true duplicates")
    ap.add_argument("--no-quality", action="store_true", help="don't flag screenshots, blurry, dark or document photos")
    ap.add_argument("--blur-threshold", type=float, default=s.blur_threshold, help=f"lower = flag fewer photos as blurry (default {s.blur_threshold:g})")
    ap.add_argument("--similar-seconds", type=float, default=s.similar_seconds, help=f"max seconds between similar shots (default {s.similar_seconds:g})")
    ap.add_argument("--near-threshold", type=int, default=s.near_threshold, help=f"pHash bits for near-duplicates (default {s.near_threshold})")
    ap.add_argument("--ask-again", action="store_true", help="also ask about photos you chose to keep on earlier runs")
    ap.add_argument("--workers", type=int, default=None, help="parallel analysis processes (default: CPU count)")
    ap.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR, help=f"where the cache and logs are kept (default {DEFAULT_STATE_DIR})")
    return ap


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.folder).resolve()
    if not register_heif_support():
        print("note: pillow-heif not installed, HEIC photos will be reported as unreadable")

    settings = Settings(
        near_threshold=args.near_threshold,
        similar_seconds=-1 if args.no_similar else args.similar_seconds,  # -1: no time window matches
        blur_threshold=args.blur_threshold,
        check_documents=not (args.no_documents or args.no_quality),
        workers=args.workers,
    )
    if settings.check_documents and not ocr.tesseract_available():
        print("note: Tesseract OCR not found, skipping document-photo detection "
              "(install it from https://github.com/UB-Mannheim/tesseract/wiki and re-run)")
        settings.check_documents = False

    try:
        paths = list_images(str(root))
    except NotADirectoryError as exc:
        print(exc)
        return 2
    print(f"Found {len(paths)} photos in {root}")
    if not paths:
        return 0

    store = Store(args.state_dir)
    try:
        started = time.time()
        photos = scan(paths, settings, store, lambda d, t: print(f"\r  analysing {d}/{t}", end="", flush=True))
        print(f"\r  analysed {len(photos)} photos in {time.time() - started:.0f}s")
        for p in photos:
            if p.error:
                print(f"  ! skipped unreadable {p.path}: {p.error}")

        findings = analyze(photos, settings)
        if args.no_quality:
            findings = [f for f in findings if f.kind != "single"]
        if not args.ask_again:
            findings = [f for f in findings if not store.is_kept(f.key)]

        groups = [f for f in findings if f.kind != "single"]
        singles = [f for f in findings if f.kind == "single"]
        reclaim = sum(p.size_bytes for f in findings for p in f.photos if p.path in f.delete)
        print(f"\n{len(groups)} duplicate/similar groups and {len(singles)} unwanted photos "
              f"({human_size(reclaim)} if every suggestion is accepted)")
        if not findings:
            print("Nothing to clean up.")
            return 0

        if args.dry_run:
            for f in findings:
                print(f"\n{KIND_TITLES[f.kind]}:")
                for p in f.photos:
                    tag = f"delete  <- {f.reasons[p.path]}" if p.path in f.delete else "KEEP"
                    print(f"  {tag:<40} {describe(p, root)}")
            return 0

        log_dir = args.state_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"deleted_{datetime.now():%Y%m%d_%H%M%S}.tsv"
        reviewer = Reviewer(root, store, log_path)
        try:
            finished = reviewer.review(findings)
        except (KeyboardInterrupt, EOFError):
            finished = False
        print(f"\n{'Done' if finished else 'Stopped'}: moved {len(reviewer.deleted)} photos "
              f"({human_size(reviewer.freed)}) to the Recycle Bin.")
        if reviewer.deleted:
            print(f"List of deleted files: {log_path}")
            print("Reminder: deleting local files does not remove them from Google Photos. "
                  "Delete the same photos there (or re-upload the cleaned folder) to free cloud storage.")
        return 0
    finally:
        store.close()
