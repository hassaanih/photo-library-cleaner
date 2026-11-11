from app.pipeline.hashing import close_pairs, hamming_distance


def test_hamming_distance():
    assert hamming_distance(0xFF00, 0xFF00) == 0
    assert hamming_distance(0b1011, 0b0001) == 2


def test_close_pairs_finds_only_pairs_within_threshold():
    hashes = [0x0, 0x1, 0xFFFF, 0x3]  # 0~1 (1 bit), 0~3 (2 bits), 1~3 (1 bit); 0xFFFF is far
    assert set(close_pairs(hashes, 2)) == {(0, 1), (0, 3), (1, 3)}
    assert set(close_pairs(hashes, 0)) == set()


def test_close_pairs_handles_full_64_bit_hashes():
    big = (1 << 64) - 1
    assert list(close_pairs([big, big ^ 1], 1)) == [(0, 1)]
