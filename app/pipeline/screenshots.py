"""Heuristics for telling screenshots apart from camera photos."""

import re
from pathlib import Path
from typing import Optional

SCREENSHOT_NAME = re.compile(r"screen[\s_-]?shot|scrnshot|screen[\s_-]?capture", re.IGNORECASE)

# Common phone and monitor aspect ratios (long side / short side).
SCREEN_RATIOS = (16 / 9, 16 / 10, 19.5 / 9, 20 / 9, 19 / 9, 18 / 9, 21 / 9, 4 / 3)


def is_screenshot(path: str, width: int, height: int, camera: Optional[str]) -> bool:
    if SCREENSHOT_NAME.search(Path(path).name) or SCREENSHOT_NAME.search(Path(path).parent.name):
        return True
    # Screenshots are usually PNGs with no camera make/model and a screen-shaped size.
    if camera or Path(path).suffix.lower() != ".png" or min(width, height) == 0:
        return False
    ratio = max(width, height) / min(width, height)
    return any(abs(ratio - r) < 0.02 for r in SCREEN_RATIOS)
