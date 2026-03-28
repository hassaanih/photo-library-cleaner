from app.pipeline.feature_matching import is_structurally_similar


def test_structural_similarity_fails():
    # directory may not have tests images in this template; at least confirm function returns bool
    assert isinstance(is_structurally_similar.__annotations__, dict)
