import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter


def scene(seed: int, size=(800, 600)) -> Image.Image:
    """A photo-like test image: random coloured shapes on a gradient, distinct per seed."""
    rng = np.random.default_rng(seed)
    w, h = size
    grad = np.linspace(40, 200, w, dtype=np.uint8)[None, :, None].repeat(h, 0).repeat(3, 2)
    img = Image.fromarray(grad)
    draw = ImageDraw.Draw(img)
    for _ in range(25):
        x0, y0 = int(rng.integers(0, w - 50)), int(rng.integers(0, h - 50))
        x1, y1 = x0 + int(rng.integers(30, 250)), y0 + int(rng.integers(30, 250))
        color = tuple(int(c) for c in rng.integers(0, 256, 3))
        (draw.ellipse if rng.random() < 0.5 else draw.rectangle)((x0, y0, x1, y1), fill=color)
    return img


@pytest.fixture
def make_photo(tmp_path):
    def _make(name: str, img: Image.Image, exif_time: str | None = None, **save_kw) -> str:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if exif_time:
            exif = Image.Exif()
            exif.get_ifd(0x8769)[36867] = exif_time
            save_kw["exif"] = exif
        img.save(path, **save_kw)
        return str(path)

    return _make


def blurred(img: Image.Image, radius: float = 8) -> Image.Image:
    return img.filter(ImageFilter.GaussianBlur(radius))
