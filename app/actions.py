"""Deleting photos, shared by the command line and the web UI."""

from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from app.pipeline.connectors import sidecar_paths
from app.pipeline.photo import PhotoInfo
from app.store import Store


def default_trash() -> Callable[[str], None]:
    from send2trash import send2trash

    return send2trash


def move_to_trash(
    p: PhotoInfo,
    reason: str,
    log_path: Path,
    store: Optional[Store] = None,
    trash: Optional[Callable[[str], None]] = None,
) -> None:
    """Moves a photo (and its Google Takeout .json files) to the Recycle Bin and logs it.

    Raises if the photo itself can't be moved.
    """
    trash = trash or default_trash()
    trash(p.path)
    for sidecar in sidecar_paths(p.path):
        try:
            trash(str(sidecar))
        except Exception:
            pass
    if store:
        store.forget_photo(p.path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as log:
        log.write(f"{datetime.now().isoformat(timespec='seconds')}\t{reason}\t{p.path}\n")
