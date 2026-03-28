import cv2
import numpy as np


def find_keypoints_descriptors(image_path: str):
    img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    orb = cv2.ORB_create(2000)
    kp, des = orb.detectAndCompute(img, None)
    return kp, des


def match_images(img1_path: str, img2_path: str):
    _, des1 = find_keypoints_descriptors(img1_path)
    _, des2 = find_keypoints_descriptors(img2_path)
    if des1 is None or des2 is None:
        return 0

    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = bf.match(des1, des2)
    matches = sorted(matches, key=lambda x: x.distance)
    return len(matches)


def is_structurally_similar(img1_path: str, img2_path: str, min_matches: int = 50) -> bool:
    score = match_images(img1_path, img2_path)
    return score >= min_matches
