"""Préréglages de qualité : vitesse contre netteté.

Ce qui change réellement la netteté et la vitesse :

  pdf_width    largeur (en pixels) des pages extraites d'un PDF. Plus c'est
               large, plus le texte est net pour l'OCR et le rendu, mais plus
               l'OCR, l'effacement et l'export sont lents et lourds.
               (Les pages d'un CBZ gardent leur taille d'origine.)
  png_level    compression PNG des pages extraites (0 à 9) : sans perte, ne
               change que le temps d'écriture et la taille des fichiers.
  jpeg_quality qualité JPEG, utilisée seulement par l'export PDF de secours
               (quand img2pdf n'est pas installé).
  pdf_dpi      taille des pages du PDF exporté (96 dpi = 1200 px -> 900 pt).
               Ne change PAS la netteté : les pixels sont intégrés tels quels.
               Les pages très hautes sont automatiquement agrandies pour
               rester sous la limite de 14 400 points d'un PDF.
"""

DEFAULT_QUALITY = "balanced"

QUALITY_PRESETS = {
    "fast": {
        "label": "Rapide",
        "pdf_width": 900,
        "png_level": 1,
        "jpeg_quality": 80,
        "pdf_dpi": 96,
    },
    "balanced": {
        "label": "Équilibré",
        "pdf_width": 1200,
        "png_level": 6,
        "jpeg_quality": 90,
        "pdf_dpi": 96,
    },
    "sharp": {
        "label": "Netteté maximale",
        "pdf_width": 1800,
        "png_level": 6,
        "jpeg_quality": 95,
        "pdf_dpi": 96,
    },
}


def get_quality(name):
    """Préréglage demandé, ou le préréglage par défaut si le nom est inconnu."""

    return QUALITY_PRESETS.get(name) or QUALITY_PRESETS[DEFAULT_QUALITY]
