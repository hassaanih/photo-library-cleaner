from app.pipeline.embeddings import cosine_similarity


def test_cosine_similarity():
    assert cosine_similarity([1, 0, 0], [1, 0, 0]) == 1.0
    assert 0.0 <= cosine_similarity([1, 0, 0], [0, 1, 0]) <= 1.0
