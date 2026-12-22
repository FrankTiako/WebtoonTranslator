"""Découpage d'un CBZ en pages, et réassemblage."""

import io
import zipfile

import pytest
from PIL import Image

from documents.exporter import export_cbz
from documents.pdf_extractor import extract_document_pages, extract_single_page


def png(width):
    buffer = io.BytesIO()
    Image.new("RGB", (width, 10), "white").save(buffer, "PNG")
    return buffer.getvalue()


def make_cbz(path, entries):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return path


def widths(paths):
    result = []
    for path in paths:
        with Image.open(path) as image:
            result.append(image.width)
    return result


@pytest.fixture
def cbz(tmp_path):
    return make_cbz(tmp_path / "c.cbz", [
        ("page10.png", png(10)), ("page2.png", png(2)),
        ("page1.png", png(1)), ("ComicInfo.xml", "<x/>"),
        ("__MACOSX/page1.png", png(99)), (".cache.png", png(98)),
    ])


def test_ordre_naturel_et_fichiers_ignores(cbz, tmp_path):
    seen = []
    pages = extract_document_pages(
        cbz, tmp_path / "out",
        progress_callback=lambda i, n: seen.append((i, n))
    )
    assert [p.name for p in pages] == ["001.png", "002.png", "003.png"]
    assert widths(pages) == [1, 2, 10]
    assert seen == [(1, 3), (2, 3), (3, 3)]


def test_chemins_dangereux_restent_dans_le_dossier(tmp_path):
    archive = make_cbz(tmp_path / "x.cbz", [("../../evil.png", png(5))])
    pages = extract_document_pages(archive, tmp_path / "out")
    assert [p.parent for p in pages] == [tmp_path / "out"]
    assert not (tmp_path.parent / "evil.png").exists()


@pytest.mark.parametrize("number, width", [(1, 1), (3, 10), (50, 10)])
def test_une_seule_page(cbz, tmp_path, number, width):
    page = extract_single_page(cbz, number, tmp_path / "one")
    assert widths([page]) == [width]


def test_archive_sans_image(tmp_path):
    archive = make_cbz(tmp_path / "v.cbz", [("a.txt", "rien")])

    with pytest.raises(ValueError, match="Aucune image"):
        extract_document_pages(archive, tmp_path / "out")


def test_export_renumerote_et_garde_l_extension(make_pages, tmp_path):
    pages = make_pages(["b.jpg", "a.webp"])
    output = export_cbz(pages, tmp_path / "o.cbz", title="A & B")

    with zipfile.ZipFile(output) as archive:
        assert archive.namelist() == ["001.jpg", "002.webp", "ComicInfo.xml"]
        assert b"A &amp; B" in archive.read("ComicInfo.xml")
