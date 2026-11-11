"""Image quality measures: sharpness and exposure."""

import cv2
import numpy as np


def sharpness(gray: np.ndarray) -> float:
    """Variance of the Laplacian: low values mean few edges, i.e. blur or out-of-focus."""
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def brightness_stats(gray: np.ndarray) -> tuple[float, float, float]:
    """Mean, 5th and 95th percentile brightness on a 0-255 scale."""
    p5, p95 = np.percentile(gray, [5, 95])
    return float(gray.mean()), float(p5), float(p95)


def is_blurry(sharp: float, threshold: float) -> bool:
    return sharp < threshold


def is_too_dark(mean: float, p95: float) -> bool:
    return mean < 35 and p95 < 90


def is_overexposed(mean: float, p5: float) -> bool:
    return mean > 235 and p5 > 200
