"""Réassemblage des images traduites en CBZ ou en PDF."""

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image

try:
    import img2pdf
except ImportError:
    img2pdf = None


OUTPUT_FORMATS = ("images", "cbz", "pdf")


def export_cbz(image_paths, output_path, title=None, language=None):
    """Crée un fichier CBZ (archive ZIP d'images) dans l'ordre donné."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    image_paths = [Path(path) for path in image_paths]

    if not image_paths:
        raise ValueError("Aucune image à exporter.")

    digits = max(3, len(str(len(image_paths))))

    # ZIP_STORED : les PNG/JPG sont déjà compressés, inutile de recompresser
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_STORED) as archive:

        for index, path in enumerate(image_paths, start=1):

            archive.write(
                path,
                arcname=f"{index:0{digits}d}{path.suffix.lower()}"
            )

        if title or language:

            lines = ['<?xml version="1.0" encoding="utf-8"?>', "<ComicInfo>"]

            if title:
                lines.append(f"  <Title>{escape(title)}</Title>")

            if language:
                lines.append(
                    f"  <LanguageISO>{escape(language)}</LanguageISO>"
                )

            lines.append(f"  <PageCount>{len(image_paths)}</PageCount>")
            lines.append("</ComicInfo>")

            archive.writestr("ComicInfo.xml", "\n".join(lines))

    return output_path


# Limite de la taille d'une page PDF : 200 pouces = 14 400 points
PDF_MAX_PAGE_POINTS = 14400

# Sans img2pdf, Pillow charge toutes les pages en mémoire : au-delà de ce
# nombre de pixels (~ 60 pages de 1200 x 5000), on préfère s'arrêter avec un
# message clair plutôt que de saturer la mémoire.
PILLOW_MAX_PIXELS = 400_000_000


def _page_layout(base_dpi):
    """Fonction de mise en page pour img2pdf : une page = une image, à
    base_dpi, mais la page est agrandie (dpi réduit) si l'image est si
    haute qu'elle dépasserait la limite de taille d'une page PDF."""

    def layout(width_px, height_px, ndpi):

        dpi = float(base_dpi)

        if height_px * 72.0 / dpi > PDF_MAX_PAGE_POINTS:
            dpi = height_px * 72.0 / PDF_MAX_PAGE_POINTS

        if width_px * 72.0 / dpi > PDF_MAX_PAGE_POINTS:
            dpi = width_px * 72.0 / PDF_MAX_PAGE_POINTS

        width = width_px * 72.0 / dpi
        height = height_px * 72.0 / dpi

        return width, height, width, height

    return layout


def export_pdf(image_paths, output_path, dpi=96, jpeg_quality=90):
    """Crée un PDF avec une image par page.

    Avec img2pdf (installé via requirements.txt), les images sont
    intégrées sans recompression et sans être chargées toutes en
    mémoire : la netteté est celle des images traduites, quel que soit
    le dpi. Le dpi ne sert qu'à fixer la taille des pages.

    Sans img2pdf, repli sur Pillow : ré-encodage JPEG (jpeg_quality) et
    toutes les pages en mémoire. Un chapitre trop volumineux est alors
    refusé avec un message explicite.
    """

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    image_paths = [Path(path) for path in image_paths]

    if not image_paths:
        raise ValueError("Aucune image à exporter.")

    if img2pdf is not None:

        with open(output_path, "wb") as file:
            file.write(
                img2pdf.convert(
                    [str(path) for path in image_paths],
                    layout_fun=_page_layout(dpi)
                )
            )

        return output_path

    # Repli avec Pillow : on vérifie d'abord la taille totale
    total_pixels = 0

    for path in image_paths:
        with Image.open(path) as image:
            total_pixels += image.width * image.height

    if total_pixels > PILLOW_MAX_PIXELS:
        raise RuntimeError(
            "Le module img2pdf n'est pas installé et ce chapitre est trop "
            "volumineux pour l'export PDF de secours (risque de saturer la "
            "mémoire). Installez-le avec : pip install img2pdf"
        )

    print(
        "img2pdf absent : export PDF de secours avec Pillow "
        "(pages ré-encodées en JPEG).",
        flush=True
    )

    images = [
        Image.open(path).convert("RGB")
        for path in image_paths
    ]

    try:
        images[0].save(
            output_path,
            "PDF",
            save_all=True,
            append_images=images[1:],
            resolution=float(dpi),
            quality=int(jpeg_quality)
        )
    finally:
        for image in images:
            image.close()

    return output_path


def export_document(image_paths, output_base, output_format, title=None,
                    language=None, dpi=96, jpeg_quality=90):
    """Exporte vers le format choisi.

    output_base : chemin sans extension (ex. sortie/Chapitre12).
    output_format : "cbz" ou "pdf".
    Retourne le chemin du fichier créé.
    """

    output_base = Path(output_base)

    if output_format == "cbz":
        return export_cbz(
            image_paths,
            output_base.parent / f"{output_base.name}.cbz",
            title=title,
            language=language
        )

    if output_format == "pdf":
        return export_pdf(
            image_paths,
            output_base.parent / f"{output_base.name}.pdf",
            dpi=dpi,
            jpeg_quality=jpeg_quality
        )

    raise ValueError(f"Format d'export non pris en charge : {output_format}")
