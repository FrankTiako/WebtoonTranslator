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


def export_pdf(image_paths, output_path):
    """Crée un PDF avec une image par page.

    Si la bibliothèque img2pdf est installée, les images sont intégrées
    sans recompression et sans les charger toutes en mémoire (conseillé
    pour les longues bandes verticales). Sinon, Pillow est utilisé.
    """

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    image_paths = [Path(path) for path in image_paths]

    if not image_paths:
        raise ValueError("Aucune image à exporter.")

    if img2pdf is not None:

        # 96 dpi : garde les pages hautes sous la limite de taille du PDF
        layout = img2pdf.get_fixed_dpi_layout_fun((96, 96))

        with open(output_path, "wb") as file:
            file.write(
                img2pdf.convert(
                    [str(path) for path in image_paths],
                    layout_fun=layout
                )
            )

        return output_path

    # Repli avec Pillow (ré-encode en JPEG et garde tout en mémoire)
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
            resolution=96.0
        )
    finally:
        for image in images:
            image.close()

    return output_path


def export_document(image_paths, output_base, output_format, title=None,
                    language=None):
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
            output_base.parent / f"{output_base.name}.pdf"
        )

    raise ValueError(f"Format d'export non pris en charge : {output_format}")
