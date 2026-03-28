import imagehash
from PIL import Image
from typing import List, Tuple


def compute_phash(image_path: str) -> str:
    img = Image.open(image_path)
    return str(imagehash.phash(img))


def hamming_distance(hash1: str, hash2: str) -> int:
    return imagehash.hex_to_hash(hash1) - imagehash.hex_to_hash(hash2)


def group_near_duplicates(image_paths: List[str], threshold: int = 5) -> List[List[str]]:
    buckets: List[List[str]] = []
    hashes = [(p, compute_phash(p)) for p in image_paths]
    for path, h in hashes:
        placed = False
        for bucket in buckets:
            bpath = bucket[0]
            bh = next(xh for xp, xh in hashes if xp == bpath)
            if hamming_distance(h, bh) <= threshold:
                bucket.append(path)
                placed = True
                break
        if not placed:
            buckets.append([path])
    return buckets
