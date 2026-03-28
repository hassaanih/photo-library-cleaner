import os
from pathlib import Path


def list_images(directory: str):
    p = Path(directory)
    return [str(x) for x in p.glob('**/*') if x.suffix.lower() in ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']]


def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)


def clean_temp(paths):
    for p in paths:
        try:
            os.remove(p)
        except FileNotFoundError:
            pass
