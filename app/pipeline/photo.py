"""Analyse a single photo: fingerprints, metadata and quality measures."""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Optional

import numpy as np
from PIL import Image, ImageOps

from . import hashing, ocr, quality, screenshots
from .connectors import register_heif_support, sidecar_paths

register_heif_support()  # also runs in worker processes, which import this module

ANALYSIS_SIZE = 1024  # hashing / sharpness / exposure work on a downscaled copy
OCR_SIZE = 2048

EXIF_IFD = 0x8769
TAG_DATETIME_ORIGINAL = 36867
TAG_DATETIME = 306
TAG_MAKE = 271
TAG_MODEL = 272
TAG_ORIENTATION = 274


@dataclass
class PhotoInfo:
    path: str
    size_bytes: int
    mtime_ns: int
    sha256: str = ""
    phash: int = 0
    width: int = 0
    height: int = 0
    taken_at: Optional[float] = None  # unix timestamp; None if unknown
    camera: Optional[str] = None
    sharpness: float = 0.0
    brightness: float = 0.0
    dark_p95: float = 0.0
    bright_p5: float = 0.0
    words: Optional[int] = None  # None = OCR not run
    error: Optional[str] = None

    @property
    def pixels(self) -> int:
        return self.width * self.height

    def to_json(self) -> str:
        d = asdict(self)
        d["phash"] = str(self.phash)  # 64-bit ints don't survive every JSON reader
        return json.dumps(d)

    @classmethod
    def from_json(cls, s: str) -> "PhotoInfo":
        d = json.loads(s)
        d["phash"] = int(d["phash"])
        return cls(**d)


def _parse_exif_time(value) -> Optional[float]:
    try:
        return datetime.strptime(str(value).strip()[:19], "%Y:%m:%d %H:%M:%S").timestamp()
    except ValueError:
        return None


def _takeout_time(path: str) -> Optional[float]:
    for sidecar in sidecar_paths(path):
        try:
            data = json.loads(sidecar.read_text(encoding="utf-8"))
            return float(data["photoTakenTime"]["timestamp"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def _read_metadata(img: Image.Image, path: str) -> tuple[Optional[float], Optional[str], int]:
    exif = img.getexif()
    sub = exif.get_ifd(EXIF_IFD)
    taken = _parse_exif_time(sub.get(TAG_DATETIME_ORIGINAL) or exif.get(TAG_DATETIME) or "")
    if taken is None:
        taken = _takeout_time(path)
    camera = " ".join(str(exif.get(t, "")).strip("\x00 ") for t in (TAG_MAKE, TAG_MODEL)).strip()
    return taken, camera or None, int(exif.get(TAG_ORIENTATION, 1) or 1)


def analyze_photo(path: str, run_ocr: bool = False) -> PhotoInfo:
    st = os.stat(path)
    info = PhotoInfo(path=path, size_bytes=st.st_size, mtime_ns=st.st_mtime_ns)
    try:
        info.sha256 = hashing.file_sha256(path)
        with Image.open(path) as img:
            w, h = img.size
            info.taken_at, info.camera, orientation = _read_metadata(img, path)
            info.width, info.height = (h, w) if orientation in (5, 6, 7, 8) else (w, h)

            img.draft("RGB", (OCR_SIZE, OCR_SIZE))  # fast JPEG downscale while decoding
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((OCR_SIZE, OCR_SIZE))

        small = img.copy()
        small.thumbnail((ANALYSIS_SIZE, ANALYSIS_SIZE))
        gray = np.asarray(small.convert("L"))

        info.phash = hashing.phash_int(small)
        info.sharpness = quality.sharpness(gray)
        info.brightness, info.bright_p5, info.dark_p95 = quality.brightness_stats(gray)

        if run_ocr:  # screenshots are flagged anyway, so don't spend OCR time on them
            is_shot = screenshots.is_screenshot(path, info.width, info.height, info.camera)
            info.words = 0 if is_shot else ocr.word_count(img)
    except Exception as exc:  # unreadable/corrupt file: report it, don't crash the scan
        info.error = f"{type(exc).__name__}: {exc}"
    return info
