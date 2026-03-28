from app.pipeline.hashing import hamming_distance


def test_hamming_distance():
    assert hamming_distance('ff00ff00ff00ff00', 'ff00ff00ff00ff00') == 0
    assert hamming_distance('ff00ff00ff00ff00', '00ff00ff00ff00ff') > 0
