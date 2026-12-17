
from pathlib import Path
from PIL import ImageFont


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

            return ImageFont.truetype(
                str(path),
                size
            )

        for path in self.candidates:

            if path.exists():
                return ImageFont.truetype(
                    str(path),
                    size
                )

        return ImageFont.load_default()
