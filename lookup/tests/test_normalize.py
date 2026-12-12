from app.normalize import extract_piece_count, looks_puzzle_like, normalize_barcode


def test_barcode_normalization_mirrors_piecekeeper():
    assert normalize_barcode("  4009991234567 \n") == "4009991234567"


def test_unit_keywords_in_several_languages():
    assert extract_piece_count("Ravensburger Puzzle 1000 pcs. Sunset") == 1000
    assert extract_piece_count("Schmidt Spiele Puzzle 500 Teile Karussell") == 500
    assert extract_piece_count("Educa Borras 1500 pcs Paris Rooftops") == 1500
    assert extract_piece_count("Clementoni 2000-piece Colosseum") == 2000
    assert extract_piece_count("Puzzle 1,000 pieces") == 1000
    assert extract_piece_count("Puzzle 1.000 pcs") == 1000


def test_bare_numbers_need_a_puzzle_context():
    # A yogurt must not become a puzzle.
    assert extract_piece_count("Dove Soap Bar 250 g", "Beauty") is None
    # ...but a puzzle row can carry the count without a unit keyword.
    assert extract_piece_count("Puzzle 1000", "Puzzles") == 1000
    assert extract_piece_count("Harbor at Dusk") is None


def test_implausible_counts_are_ignored():
    # "330 ml" style numbers never pass the range check.
    assert extract_piece_count("Puzzle 5 pcs Junior") is None
    assert extract_piece_count("Puzzle 99000 pcs Mistake") is None


def test_puzzle_like_detection():
    assert looks_puzzle_like("Ravensburger Puzzle 1000", "")
    assert looks_puzzle_like("", "Пазлы для взрослых")
    assert looks_puzzle_like("Jigsaw 500 pieces", "Toys")
    assert not looks_puzzle_like("Dove Soap Bar", "Beauty")
