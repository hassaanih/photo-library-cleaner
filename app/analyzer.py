"""Turn per-photo measurements into review items: duplicate groups, similar-shot groups,
and individual unwanted photos (screenshots, blurry, dark, documents)."""

import hashlib
import os
import re
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from typing import Callable, Optional

from app.pipeline import hashing, ocr, quality, screenshots
from app.pipeline.photo import PhotoInfo, analyze_photo
from app.store import Store

COPY_NAME = re.compile(r"\(\d+\)|\bcopy\b", re.IGNORECASE)


@dataclass
class Settings:
    near_threshold: int = 6  # pHash bits: at or below this, two photos are the same picture
    similar_threshold: int = 20  # looser pHash limit for shots taken moments apart
    similar_seconds: float = 10.0  # max time gap between "similar shots"
    blur_threshold: float = 60.0  # Laplacian variance below this counts as blurry
    document_words: int = 25  # OCR words at or above this counts as a document photo
    check_documents: bool = True
    workers: Optional[int] = None


@dataclass
class Finding:
    kind: str  # "duplicates" | "similar" | "single"
    photos: list[PhotoInfo]  # for groups, photos[0] is the suggested keeper
    reasons: dict[str, str] = field(default_factory=dict)  # path -> why it's flagged
    delete: set[str] = field(default_factory=set)  # paths suggested for deletion

    @property
    def key(self) -> str:
        """Stable identity used to remember a "keep" decision across runs."""
        if self.kind == "single":
            p = self.photos[0]
            return f"single:{p.sha256}:{self.reasons[p.path]}"
        digest = hashlib.sha1(",".join(sorted(p.sha256 for p in self.photos)).encode()).hexdigest()
        return f"group:{digest}"


# --- scanning ---------------------------------------------------------------


def scan(
    paths: list[str],
    settings: Settings,
    store: Optional[Store] = None,
    progress: Callable[[int, int], None] = lambda done, total: None,
) -> list[PhotoInfo]:
    run_ocr = settings.check_documents
    results: list[PhotoInfo] = []
    todo: list[str] = []
    for p in paths:
        st = os.stat(p)
        cached = store.cached_photo(p, st.st_size, st.st_mtime_ns, run_ocr) if store else None
        if cached:
            results.append(cached)
        else:
            todo.append(p)
    progress(len(results), len(paths))

    if todo:
        work = partial(analyze_photo, run_ocr=run_ocr)
        fresh: list[PhotoInfo] = []
        with ProcessPoolExecutor(max_workers=settings.workers) as pool:
            for info in pool.map(work, todo, chunksize=8):
                fresh.append(info)
                progress(len(results) + len(fresh), len(paths))
                if store and len(fresh) % 200 == 0:
                    store.save_photos(fresh[-200:])
        if store:
            store.save_photos(fresh[len(fresh) - len(fresh) % 200 :])
        results += fresh
    return results


# --- grouping ---------------------------------------------------------------


class _UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int) -> None:
        self.parent[self.find(a)] = self.find(b)


def _keeper_score(p: PhotoInfo, similar: bool) -> tuple:
    not_a_copy = not COPY_NAME.search(os.path.basename(p.path))
    if similar:  # among burst shots, the sharpest one wins
        return (p.sharpness, p.pixels, p.size_bytes, not_a_copy)
    return (p.pixels, p.sharpness, p.size_bytes, not_a_copy)


def find_groups(photos: list[PhotoInfo], settings: Settings) -> list[Finding]:
    uf = _UnionFind(len(photos))

    for i, j in hashing.close_pairs([p.phash for p in photos], settings.near_threshold):
        uf.union(i, j)
    by_sha: dict[str, int] = {}
    for i, p in enumerate(photos):  # identical bytes are always duplicates
        if p.sha256 in by_sha:
            uf.union(i, by_sha[p.sha256])
        else:
            by_sha[p.sha256] = i

    timed = sorted((p.taken_at, i) for i, p in enumerate(photos) if p.taken_at is not None)
    for a in range(len(timed)):
        t0, i = timed[a]
        for t1, j in timed[a + 1 :]:
            if t1 - t0 > settings.similar_seconds:
                break
            if hashing.hamming_distance(photos[i].phash, photos[j].phash) <= settings.similar_threshold:
                uf.union(i, j)

    members: dict[int, list[PhotoInfo]] = {}
    for i, p in enumerate(photos):
        members.setdefault(uf.find(i), []).append(p)

    findings = []
    for group in members.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda p: p.path)
        dup_only = all(
            p.sha256 == group[0].sha256
            or hashing.hamming_distance(p.phash, group[0].phash) <= settings.near_threshold
            for p in group
        )
        similar = not dup_only
        group.sort(key=lambda p: _keeper_score(p, similar), reverse=True)
        keeper = group[0]
        f = Finding(kind="similar" if similar else "duplicates", photos=group)
        for p in group[1:]:
            dist = hashing.hamming_distance(p.phash, keeper.phash)
            if p.sha256 == keeper.sha256:
                f.reasons[p.path] = "exact copy"
            elif dist <= settings.near_threshold:
                f.reasons[p.path] = "near-duplicate (resized/re-saved)"
            else:
                f.reasons[p.path] = "similar shot, less sharp"
            f.delete.add(p.path)
        findings.append(f)

    findings.sort(key=lambda f: (f.kind != "duplicates", f.photos[0].path))
    return findings


# --- single-photo checks -----------------------------------------------------


def single_reasons(p: PhotoInfo, settings: Settings) -> list[str]:
    if screenshots.is_screenshot(p.path, p.width, p.height, p.camera):
        return ["screenshot"]
    reasons = []
    if settings.check_documents and p.words is not None and ocr.is_document(p.words, settings.document_words):
        reasons.append("photo of a document")
    if quality.is_too_dark(p.brightness, p.dark_p95):
        reasons.append("too dark")
    elif quality.is_overexposed(p.brightness, p.bright_p5):
        reasons.append("overexposed")
    elif quality.is_blurry(p.sharpness, settings.blur_threshold):
        reasons.append("blurry")
    return reasons


def find_singles(photos: list[PhotoInfo], settings: Settings, grouped: set[str]) -> list[Finding]:
    findings = []
    for p in photos:
        if p.path in grouped:
            continue
        reasons = single_reasons(p, settings)
        if reasons:
            findings.append(Finding("single", [p], {p.path: ", ".join(reasons)}, {p.path}))
    findings.sort(key=lambda f: (f.reasons[f.photos[0].path], f.photos[0].path))
    return findings


def analyze(photos: list[PhotoInfo], settings: Settings) -> list[Finding]:
    readable = [p for p in photos if not p.error]
    groups = find_groups(readable, settings)
    grouped = {p.path for f in groups for p in f.photos}
    return groups + find_singles(readable, settings, grouped)
