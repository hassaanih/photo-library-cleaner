"""Detecting photos of documents (receipts, paperwork, whiteboards) by how much text they contain."""

import re
import shutil

from PIL import Image

WORD = re.compile(r"[A-Za-z]{3,}")


def tesseract_available() -> bool:
    try:
        import pytesseract
    except ImportError:
        return False
    if shutil.which("tesseract"):
        return True
    try:
        pytesseract.get_tesseract_version()  # honours a custom pytesseract.tesseract_cmd
        return True
    except Exception:
        return False


def count_words(text: str) -> int:
    return len(WORD.findall(text))


def word_count(img: Image.Image) -> int:
    import pytesseract

    return count_words(pytesseract.image_to_string(img.convert("L")))


def is_document(words: int, threshold: int) -> bool:
    return words >= threshold
