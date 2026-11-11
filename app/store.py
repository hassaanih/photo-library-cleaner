"""Local SQLite state: cached photo analysis (so re-scans are fast) and "keep" decisions
(so you aren't asked about the same photos again)."""

import sqlite3
import time
from pathlib import Path
from typing import Optional

from app.pipeline.photo import PhotoInfo

DEFAULT_STATE_DIR = Path.home() / ".docuvision"


class Store:
    def __init__(self, state_dir: Path = DEFAULT_STATE_DIR):
        state_dir.mkdir(parents=True, exist_ok=True)
        self.state_dir = state_dir
        self.db = sqlite3.connect(state_dir / "docuvision.db")
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS photos (
                path TEXT PRIMARY KEY, size_bytes INTEGER, mtime_ns INTEGER, data TEXT);
            CREATE TABLE IF NOT EXISTS kept (key TEXT PRIMARY KEY, decided_at REAL);
            """
        )

    def cached_photo(self, path: str, size_bytes: int, mtime_ns: int, need_ocr: bool) -> Optional[PhotoInfo]:
        row = self.db.execute(
            "SELECT data FROM photos WHERE path=? AND size_bytes=? AND mtime_ns=?",
            (path, size_bytes, mtime_ns),
        ).fetchone()
        if not row:
            return None
        info = PhotoInfo.from_json(row[0])
        if info.error or (need_ocr and info.words is None):
            return None
        return info

    def save_photos(self, infos: list[PhotoInfo]) -> None:
        self.db.executemany(
            "INSERT OR REPLACE INTO photos VALUES (?, ?, ?, ?)",
            [(i.path, i.size_bytes, i.mtime_ns, i.to_json()) for i in infos],
        )
        self.db.commit()

    def forget_photo(self, path: str) -> None:
        self.db.execute("DELETE FROM photos WHERE path=?", (path,))
        self.db.commit()

    def is_kept(self, key: str) -> bool:
        return self.db.execute("SELECT 1 FROM kept WHERE key=?", (key,)).fetchone() is not None

    def remember_kept(self, key: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO kept VALUES (?, ?)", (key, time.time()))
        self.db.commit()

    def close(self) -> None:
        self.db.close()
