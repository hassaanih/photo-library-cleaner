"""Finding photo files on disk, plus the Google Takeout JSON files that sit beside them."""

from pathlib import Path
from typing import List

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".heic", ".heif"}


def register_heif_support() -> bool:
    """Let Pillow open HEIC/HEIF photos (iPhone default). Returns False if pillow-heif is missing."""
    try:
        from pillow_heif import register_heif_opener
    except ImportError:
        return False
    register_heif_opener()
    return True


def list_images(directory: str) -> List[str]:
    root = Path(directory).resolve()  # absolute paths keep the analysis cache stable
    if not root.is_dir():
        raise NotADirectoryError(f"Not a folder: {directory}")
    return sorted(
        str(p) for p in root.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    )


def sidecar_paths(image_path: str) -> List[Path]:
    """Google Takeout metadata files for a photo, e.g. IMG_1.jpg.json or IMG_1.jpg.supplemental-metadata.json."""
    p = Path(image_path)
    exact = p.with_name(p.name + ".json")
    found = [exact] if exact.exists() else []
    found += [x for x in p.parent.glob(f"{p.name}.*.json") if x != exact]
    return found
