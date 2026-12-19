from functools import lru_cache
from pathlib import Path
from PIL import ImageFont


@lru_cache(maxsize=256)
def _load_font(font_path, size):
    """Charge une police une seule fois par couple (fichier, taille).

    Avant, le fichier .ttf était relu depuis le disque à chaque essai de
    taille, soit des dizaines de fois par bulle.
    """

    return ImageFont.truetype(font_path, size)


class FontManager:

    def __init__(self, font_path=None):

        self.font_path = font_path

        # Polices disponibles sous Windows
        self.candidates = [
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("C:/Windows/Fonts/segoeui.ttf"),
            Path("C:/Windows/Fonts/calibri.ttf")
        ]

    def get_font(self, size):

        if self.font_path:
            path = Path(self.font_path)

            if not path.exists():
                raise FileNotFoundError(
                    f"Police introuvable : {path}"
                )

            return _load_font(str(path), size)

        for path in self.candidates:

            if path.exists():
                return _load_font(str(path), size)

        return ImageFont.load_default()