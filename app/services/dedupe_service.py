from app.pipeline import hashing, feature_matching, embeddings


def run_dedupe(image_paths):
    groups = hashing.group_near_duplicates(image_paths)
    return groups
