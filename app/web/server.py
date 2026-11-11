"""Local web UI for the photo cleaner.

Runs on 127.0.0.1 only. Every API call must carry a per-launch random token, and the
Host header must be localhost, so other websites open in your browser can't drive it
(e.g. to delete files).
"""

import io
import mimetypes
import os
import secrets
import subprocess
import sys
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel

from app.actions import default_trash, move_to_trash
from app.analyzer import Finding, Settings, analyze, scan
from app.pipeline import ocr
from app.pipeline.connectors import list_images, register_heif_support
from app.pipeline.photo import PhotoInfo
from app.store import DEFAULT_STATE_DIR, Store

STATIC = Path(__file__).parent / "static"
BROWSER_FORMATS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def category(f: Finding) -> str:
    if f.kind != "single":
        return f.kind
    reason = f.reasons[f.photos[0].path]
    if reason == "screenshot":
        return "screenshots"
    if "document" in reason:
        return "documents"
    return "quality"


class Session:
    """State of the current scan. The app serves one user, so one session is enough."""

    def __init__(self, state_dir: Path, trash=None):
        self.lock = threading.RLock()
        self.state_dir = state_dir
        self.store = Store(state_dir)
        self.trash = trash
        self.reset()

    def reset(self) -> None:
        self.state = "idle"  # idle | scanning | ready | error
        self.done = self.total = 0
        self.message = ""
        self.root: Optional[Path] = None
        self.findings: dict[int, Finding] = {}
        self.photos: dict[str, PhotoInfo] = {}
        self.errors: list[dict] = []
        self.notes: list[str] = []
        self.deleted_count = 0
        self.freed = 0
        self.log_path = self.state_dir / "logs" / f"deleted_{datetime.now():%Y%m%d_%H%M%S}.tsv"

    # -- scanning --

    def start_scan(self, folder: str, settings: Settings, ask_again: bool, include_quality: bool) -> None:
        with self.lock:
            if self.state == "scanning":
                raise HTTPException(409, "A scan is already running.")
            self.reset()
            self.state = "scanning"
            self.message = "Finding photos…"
        threading.Thread(
            target=self._scan, args=(folder, settings, ask_again, include_quality), daemon=True
        ).start()

    def _progress(self, done: int, total: int) -> None:
        self.done, self.total = done, total
        self.message = f"Analysing photos… {done} of {total}"

    def _scan(self, folder: str, settings: Settings, ask_again: bool, include_quality: bool) -> None:
        try:
            root = Path(folder).expanduser().resolve()
            paths = list_images(str(root))
            if settings.check_documents and not ocr.tesseract_available():
                settings.check_documents = False
                self.notes.append("Tesseract OCR isn't installed, so photos of documents weren't checked.")
            self.total = len(paths)
            photos = scan(paths, settings, self.store, self._progress)
            self.message = "Comparing photos…"
            findings = analyze(photos, settings)
            if not include_quality:
                findings = [f for f in findings if f.kind != "single"]
            if not ask_again:
                findings = [f for f in findings if not self.store.is_kept(f.key)]
            with self.lock:
                self.root = root
                self.photos = {p.path: p for p in photos if not p.error}
                self.errors = [{"path": p.path, "error": p.error} for p in photos if p.error]
                self.findings = dict(enumerate(findings))
                self.state = "ready"
                self.message = ""
        except Exception as exc:
            with self.lock:
                self.state = "error"
                self.message = str(exc)

    # -- views --

    def photo_json(self, p: PhotoInfo, f: Finding) -> dict:
        try:
            name = str(Path(p.path).relative_to(self.root)) if self.root else p.path
        except ValueError:
            name = p.path
        return {
            "path": p.path,
            "name": name,
            "width": p.width,
            "height": p.height,
            "size": p.size_bytes,
            "taken_at": p.taken_at,
            "sharpness": round(p.sharpness),
            "reason": f.reasons.get(p.path, ""),
            "suggest_delete": p.path in f.delete,
        }

    def findings_json(self) -> dict:
        with self.lock:
            items = [
                {
                    "id": fid,
                    "kind": f.kind,
                    "category": category(f),
                    "photos": [self.photo_json(p, f) for p in f.photos],
                }
                for fid, f in self.findings.items()
            ]
            reclaim = sum(p.size_bytes for f in self.findings.values() for p in f.photos if p.path in f.delete)
            return {
                "root": str(self.root) if self.root else None,
                "photo_count": len(self.photos),
                "findings": items,
                "reclaimable": reclaim,
                "errors": self.errors,
                "notes": self.notes,
                "deleted_count": self.deleted_count,
                "freed": self.freed,
                "log_path": str(self.log_path) if self.deleted_count else None,
            }

    # -- actions --

    def delete(self, paths: list[str]) -> dict:
        with self.lock:
            unknown = [p for p in paths if p not in self.photos]
            if unknown:
                raise HTTPException(400, f"Not part of the current scan: {unknown[0]}")
            reason_of = {p.path: f.reasons.get(p.path, category(f)) for f in self.findings.values() for p in f.photos}
            deleted, failed = [], []
            for path in dict.fromkeys(paths):
                photo = self.photos[path]
                try:
                    move_to_trash(photo, reason_of.get(path, "chosen in UI"), self.log_path, self.store, self.trash)
                except Exception as exc:
                    failed.append({"path": path, "error": str(exc)})
                    continue
                deleted.append(path)
                del self.photos[path]
                self.deleted_count += 1
                self.freed += photo.size_bytes
            self._prune(set(deleted))
            return {"deleted": deleted, "failed": failed}

    def _prune(self, gone: set[str]) -> None:
        """Drops deleted photos from findings, and findings that are resolved as a result."""
        for fid in list(self.findings):
            f = self.findings[fid]
            f.photos = [p for p in f.photos if p.path not in gone]
            f.delete -= gone
            if (f.kind == "single" and not f.photos) or (f.kind != "single" and len(f.photos) < 2):
                del self.findings[fid]

    def keep(self, ids: list[int]) -> None:
        with self.lock:
            for fid in ids:
                f = self.findings.pop(fid, None)
                if f:
                    self.store.remember_kept(f.key)

    def require_photo(self, path: str) -> PhotoInfo:
        with self.lock:
            p = self.photos.get(path)
        if not p:
            raise HTTPException(404, "Unknown photo")
        return p


# --- image rendering ---------------------------------------------------------


@lru_cache(maxsize=4000)
def render_jpeg(path: str, mtime_ns: int, max_side: int) -> bytes:
    with Image.open(path) as img:
        img.draft("RGB", (max_side, max_side))
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=82)
        return buf.getvalue()


def pick_folder_dialog(initial: Optional[str]) -> Optional[str]:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        chosen = filedialog.askdirectory(initialdir=initial or str(Path.home()), title="Choose a photo folder")
    finally:
        root.destroy()
    return chosen or None


def reveal_in_file_manager(path: str) -> None:
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", str(Path(path).parent)])


# --- app ---------------------------------------------------------------------


class ScanRequest(BaseModel):
    folder: str
    similar: bool = True
    quality: bool = True
    documents: bool = True
    blur_threshold: float = Settings.blur_threshold
    similar_seconds: float = Settings.similar_seconds
    ask_again: bool = False


class PathsRequest(BaseModel):
    paths: list[str]


class IdsRequest(BaseModel):
    ids: list[int]


class BrowseRequest(BaseModel):
    initial: Optional[str] = None


def create_app(
    state_dir: Path = DEFAULT_STATE_DIR,
    token: Optional[str] = None,
    trash=None,
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost"),
) -> FastAPI:
    register_heif_support()
    token = token or secrets.token_urlsafe(24)
    session = Session(state_dir, trash or default_trash())

    @asynccontextmanager
    async def lifespan(_app):
        yield
        session.store.close()

    app = FastAPI(title="DocuVision Photo Cleaner", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.session = session
    app.state.token = token

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = request.headers.get("host", "").rsplit(":", 1)[0]
        if host not in allowed_hosts:  # blocks DNS-rebinding pages
            return JSONResponse({"detail": "Forbidden host"}, status_code=403)
        if request.url.path.startswith("/api/"):
            supplied = request.headers.get("x-token") or request.query_params.get("t")
            if not supplied or not secrets.compare_digest(supplied, token):
                return JSONResponse({"detail": "Missing or invalid token"}, status_code=403)
        return await call_next(request)

    @app.get("/", response_class=HTMLResponse)
    def index():
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace("__TOKEN__", token), headers={"Cache-Control": "no-store"})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/api/config")
    def config():
        return {
            "defaults": ScanRequest(folder="").model_dump(),
            "tesseract": ocr.tesseract_available(),
            "state_dir": str(state_dir),
        }

    @app.post("/api/browse")
    def browse(req: BrowseRequest):
        try:
            return {"folder": pick_folder_dialog(req.initial)}
        except Exception as exc:  # e.g. no tkinter / no display
            raise HTTPException(501, f"Folder dialog unavailable ({exc}). Type the folder path instead.")

    @app.post("/api/scan")
    def start_scan(req: ScanRequest):
        folder = req.folder.strip().strip('"')
        if not folder or not Path(folder).expanduser().is_dir():
            raise HTTPException(400, f"Folder not found: {folder or '(empty)'}")
        settings = Settings(
            similar_seconds=req.similar_seconds if req.similar else -1,
            blur_threshold=req.blur_threshold,
            check_documents=req.quality and req.documents,
        )
        session.start_scan(folder, settings, req.ask_again, req.quality)
        return {"ok": True}

    @app.get("/api/status")
    def status():
        return {"state": session.state, "done": session.done, "total": session.total, "message": session.message}

    @app.get("/api/findings")
    def findings():
        return session.findings_json()

    @app.post("/api/delete")
    def delete(req: PathsRequest):
        return session.delete(req.paths)

    @app.post("/api/keep")
    def keep(req: IdsRequest):
        session.keep(req.ids)
        return {"ok": True}

    @app.post("/api/reveal")
    def reveal(req: PathsRequest):
        for path in req.paths[:1]:
            reveal_in_file_manager(session.require_photo(path).path)
        return {"ok": True}

    @app.get("/api/thumb")
    def thumb(p: str, s: int = 360):
        photo = session.require_photo(p)
        try:
            data = render_jpeg(photo.path, photo.mtime_ns, max(64, min(s, 800)))
        except Exception:
            raise HTTPException(404, "Can't preview this photo")
        return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    @app.get("/api/photo")
    def photo(p: str):
        info = session.require_photo(p)
        if Path(info.path).suffix.lower() in BROWSER_FORMATS:
            data = Path(info.path).read_bytes()
            mime = mimetypes.guess_type(info.path)[0] or "application/octet-stream"
        else:  # HEIC, TIFF…: convert so the browser can show it
            data, mime = render_jpeg(info.path, info.mtime_ns, 2560), "image/jpeg"
        return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=3600"})

    return app
