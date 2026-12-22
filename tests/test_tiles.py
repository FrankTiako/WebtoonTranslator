"""Découpage des longues pages en tuiles pour l'OCR."""

import pytest

from ocr.detector import TextDetector


def tiles(height, tile_height=1500, overlap=180):
    detector = object.__new__(TextDetector)  # sans charger le modèle
    detector.tile_height = tile_height
    detector.overlap = overlap
    return detector._compute_tiles(height)


@pytest.mark.parametrize("height", [1, 800, 1500])
def test_page_courte_une_seule_tuile(height):
    assert tiles(height) == [(0, height)]


def test_valeurs_exactes():
    assert tiles(3000) == [(0, 1500), (1320, 2820), (2640, 3000)]


@pytest.mark.parametrize("height", [1501, 2999, 10_000, 43_210])
def test_couverture_et_chevauchement(height):
    result = tiles(height)
    assert result[0][0] == 0 and result[-1][1] == height
    assert all(0 < end - start <= 1500 for start, end in result)

    for (_, end), (start, _) in zip(result, result[1:]):
        assert end - start == 180
