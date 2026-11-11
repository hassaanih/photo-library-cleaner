"""Exact (SHA-256) and perceptual (pHash) fingerprints, and fast pairwise comparison."""

import hashlib
from typing import Iterator, Tuple

import imagehash
import numpy as np
from PIL import Image


def file_sha256(path: str, chunk_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def phash_int(img: Image.Image) -> int:
    """64-bit perceptual hash: visually similar images get hashes that differ in few bits."""
    return int(str(imagehash.phash(img)), 16)


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def close_pairs(hashes: list[int], threshold: int) -> Iterator[Tuple[int, int]]:
    """Yield index pairs (i, j), i < j, whose hashes differ in at most `threshold` bits.

    Vectorised one row at a time, so memory stays O(n) even for large libraries.
    """
    arr = np.array(hashes, dtype=np.uint64)
    for i in range(len(arr) - 1):
        dist = np.bitwise_count(arr[i + 1 :] ^ arr[i])
        for j in np.nonzero(dist <= threshold)[0]:
            yield i, i + 1 + int(j)
