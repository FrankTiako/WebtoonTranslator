"""Formats de sortie, correction des bulles, temps restant, journal."""

import logging

from PIL import Image

from cleaning.mask_generator import MaskGenerator
from core import edit_project
from core.app_logging import RedactingFormatter
from core.eta import EtaEstimator, format_duration
from core.image_io import output_suffix
from typesetting.text_renderer import TextRenderer


def test_extension_selon_la_taille():
    assert output_suffix("webp", 800, 5000) == ".webp"
    assert output_suffix("webp", 800, 20000) == ".jpg"
    assert output_suffix("jpg", 800, 70000) == ".png"
    assert output_suffix("png", 800, 100) == ".png"


def test_correction_d_une_bulle(tmp_path, make_pages):
    [original] = make_pages(["001.png"], size=(300, 200))
    translated = tmp_path / "out" / "001.jpg"
    translated.parent.mkdir()
    Image.open(original).save(translated)
    project = tmp_path / "out" / "_edition"

    edit_project.save_page(
        project, original, translated,
        items=[{"id": 0, "box": [[20, 20], [280, 20], [280, 90], [20, 90]]}],
        groups=[{"gid": 1, "item_ids": [0], "text": "HI", "bounds": {
            "x_min": 20, "y_min": 20, "x_max": 280, "y_max": 90}}],
        translations={1: "Salut"}, copy_original=True
    )
    original.unlink()  # comme les pages temporaires d'un PDF

    [bubbles] = edit_project.list_pages(project)
    data = edit_project.load_page(bubbles)
    edit_project.set_bubble(data, 1, "Bonjour", size=30)
    edit_project.render_saved_page(
        bubbles, data, MaskGenerator(), TextRenderer()
    )

    with Image.open(translated) as image:
        assert image.format == "JPEG"
        assert image.convert("L").getextrema()[0] < 100  # du texte dessiné

    saved = edit_project.load_page(bubbles)
    assert saved["translations"] == {"1": "Bonjour"}
    assert saved["sizes"] == {"1": 30}


def test_temps_restant():
    now = [0.0]
    eta = EtaEstimator(clock=lambda: now[0])

    now[0] = 10
    first = eta.update("ocr", 1, 4)      # 10 s par page
    assert first == 3 * 10 + 20 + 4 * 1.5
    now[0] = 20
    assert eta.update("ocr", 2, 4) < first
    assert format_duration(125) == "2 min 05 s"


def test_journal_masque_les_cles():
    record = logging.LogRecord(
        "x", logging.ERROR, "", 0,
        "refus : sk-abcdefgh12345 ?key=SECRETSECRET", None, None
    )
    text = RedactingFormatter("%(message)s").format(record)
    assert "abcdefgh" not in text and "SECRET" not in text
