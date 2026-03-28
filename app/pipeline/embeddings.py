from typing import List
from PIL import Image
import numpy as np

# we use a placeholder for an offline embedding pipeline (local pre-trained model)

def init_embedding_model():
    # optional: from sentence_transformers import SentenceTransformer
    # model = SentenceTransformer('all-MiniLM-L6-v2')
    # return model
    return None


def embed_image(image_path: str):
    img = Image.open(image_path).convert('RGB')
    arr = np.array(img.resize((224, 224))).astype('float32') / 255.0
    return arr.mean(axis=(0, 1))


def cosine_similarity(a: List[float], b: List[float]) -> float:
    a = np.array(a)
    b = np.array(b)
    if np.linalg.norm(a) == 0 or np.linalg.norm(b) == 0:
        return 0.0
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def semantic_similarity(img1_path: str, img2_path: str) -> float:
    e1 = embed_image(img1_path)
    e2 = embed_image(img2_path)
    return cosine_similarity(e1, e2)
