"""Décomposition d'un document (PDF ou CBZ) en images numérotées.

Les pages sont enregistrées sous la forme 001.png, 002.png, ... afin que
l'ordre alphabétique corresponde toujours à l'ordre de lecture.
"""

import re
import zipfile
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def _natural_sort_key(name):
    return [
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", str(name))
    ]


def _page_name(index, total, extension=".png"):
    digits = max(3, len(str(total)))
    return f"{index:0{digits}d}{extension}"


def extract_pdf_pages(
    pdf_path,
    output_dir,
    target_width=1200,
    progress_callback=None,
    png_level=6
):
    """Convertit chaque page d'un PDF en image PNG.

    target_width : largeur finale des images en pixels. Le facteur de zoom
                   est calculé page par page, ce qui donne des images de
                   même largeur même si les pages du PDF n'ont pas toutes
                   la même taille.
    progress_callback : fonction appelée avec (page_courante, total).
    png_level : compression PNG de 0 à 9 (sans perte ; 1 = rapide).

    Retourne la liste des chemins des images, dans l'ordre des pages.
    """

    pdf_path = Path(pdf_path)
    output_dir = Path(output_dir)

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF introuvable : {pdf_path}")

    output_dir.mkdir(parents=True, exist_ok=True)

    pdf = pdfium.PdfDocument(str(pdf_path))
    image_paths = []

    try:
        total = len(pdf)

        if total == 0:
            raise ValueError(f"Le PDF ne contient aucune page : {pdf_path}")

        for index in range(total):

            page = pdf[index]

            try:
                page_width = page.get_width()
                scale = target_width / page_width if page_width else 2

                bitmap = page.render(scale=scale)
                image = bitmap.to_pil().convert("RGB")

                image_path = output_dir / _page_name(index + 1, total)
                image.save(image_path, compress_level=png_level)

                image_paths.append(image_path)

            finally:
                page.close()

            if progress_callback:
                progress_callback(index + 1, total)

    finally:
        pdf.close()

    return image_paths


def _is_page(name):
    """Une entrée d'archive est-elle une page à traduire ?"""
    return (
        not name.endswith("/")
        and Path(name).suffix.lower() in IMAGE_EXTENSIONS
        and not Path(name).name.startswith(".")
        and "__MACOSX" not in name
    )


def extract_cbz_pages(cbz_path, output_dir, progress_callback=None,
                      png_level=6):
    """Extrait les images d'un CBZ (ou d'un ZIP d'images).

    Les fichiers ne sont pas extraits avec extractall : chaque image est
    relue puis réécrite sous un nom contrôlé (001.png, ...). Cela évite
    les chemins dangereux contenus dans une archive et uniformise les noms.
    """

    cbz_path = Path(cbz_path)
    output_dir = Path(output_dir)

    if not cbz_path.exists():
        raise FileNotFoundError(f"Archive introuvable : {cbz_path}")

    output_dir.mkdir(parents=True, exist_ok=True)

    image_paths = []

    with zipfile.ZipFile(cbz_path) as archive:

        members = [
            info.filename for info in archive.infolist()
            if _is_page(info.filename)
        ]

        members.sort(key=_natural_sort_key)

        total = len(members)

        if total == 0:
            raise ValueError(f"Aucune image trouvée dans : {cbz_path}")

        for index, member in enumerate(members, start=1):

            with archive.open(member) as file:
                image = Image.open(file)
                image.load()

            image = image.convert("RGB")

            image_path = output_dir / _page_name(index, total)
            image.save(image_path, compress_level=png_level)

            image_paths.append(image_path)

            if progress_callback:
                progress_callback(index, total)

    return image_paths


def extract_document_pages(
    document_path,
    output_dir,
    target_width=1200,
    progress_callback=None,
    png_level=6
):
    """Point d'entrée unique : choisit la méthode selon l'extension."""

    suffix = Path(document_path).suffix.lower()

    if suffix == ".pdf":
        return extract_pdf_pages(
            document_path,
            output_dir,
            target_width=target_width,
            progress_callback=progress_callback,
            png_level=png_level
        )

    if suffix in {".cbz", ".zip"}:
        return extract_cbz_pages(
            document_path,
            output_dir,
            progress_callback=progress_callback,
            png_level=png_level
        )

    raise ValueError(f"Format de document non pris en charge : {suffix}")


def extract_single_page(document_path, number, output_dir, target_width=1200):
    """Extrait la page `number` (à partir de 1) pour l'aperçu.

    Un numéro trop grand donne la dernière page. Retourne le chemin.
    """
    document_path = Path(document_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    image_path = output_dir / "apercu.png"

    if document_path.suffix.lower() == ".pdf":
        pdf = pdfium.PdfDocument(str(document_path))

        try:
            if len(pdf) == 0:
                raise ValueError(f"PDF vide : {document_path}")

            page = pdf[min(max(number, 1), len(pdf)) - 1]

            try:
                width = page.get_width()
                scale = target_width / width if width else 2
                page.render(scale=scale).to_pil().convert("RGB").save(image_path)
            finally:
                page.close()
        finally:
            pdf.close()

        return image_path

    with zipfile.ZipFile(document_path) as archive:
        members = sorted(
            (name for name in archive.namelist() if _is_page(name)),
            key=_natural_sort_key
        )

        if not members:
            raise ValueError(f"Aucune image trouvée dans : {document_path}")

        member = members[min(max(number, 1), len(members)) - 1]

        with archive.open(member) as file:
            Image.open(file).convert("RGB").save(image_path)

    return image_path
