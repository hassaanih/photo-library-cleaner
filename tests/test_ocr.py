from app.pipeline.ocr import count_words, is_document


def test_count_words_ignores_short_tokens_and_numbers():
    assert count_words("Total: $12.50  Thank you for shopping at ACME 42 a b") == 6


def test_is_document_threshold():
    assert is_document(30, 25)
    assert not is_document(3, 25)
