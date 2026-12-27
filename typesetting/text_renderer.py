import numpy as np
from PIL import Image, ImageDraw

from core.image_io import DEFAULT_IMAGE_QUALITY, save_image
from typesetting.font_manager import FontManager


class TextRenderer:

    def __init__(
        self,
        font_path=None,
        font_size=20,
        font_size_mode="automatic",
        png_compress_level=3,
        unify_bubble_font=True,
        bubble_gap_ratio=2.0
    ):
        self.font_manager = FontManager(font_path)
        self.font_size = font_size
        self.font_size_mode = font_size_mode

        # 0 = le plus rapide / fichier le plus gros, 9 = le plus lent.
        # Le défaut de Pillow (6) est lent sur les longues bandes.
        self.png_compress_level = png_compress_level

        # Une bulle découpée en plusieurs groupes de texte garde la même
        # taille de police. bubble_gap_ratio : écart vertical maximal entre
        # deux groupes voisins, en multiples de la taille de police.
        self.unify_bubble_font = unify_bubble_font
        self.bubble_gap_ratio = bubble_gap_ratio

        # Textes du dernier rendu qui ne tenaient pas dans leur zone
        self.last_skipped = []

    def wrap_text(self, text, font, max_width, draw):

        words = text.split()

        lines = []
        current_line = ""

        for word in words:

            candidate = (
                f"{current_line} {word}".strip()
            )

            bbox = draw.textbbox(
                (0, 0),
                candidate,
                font=font
            )

            text_width = bbox[2] - bbox[0]

            if text_width <= max_width:
                current_line = candidate

            else:

                if current_line:
                    lines.append(current_line)

                current_line = word

        if current_line:
            lines.append(current_line)

        return lines

    @staticmethod
    def _as_rgb_image(source):
        """Accepte un chemin ou une image Pillow déjà chargée."""

        if isinstance(source, Image.Image):
            return source if source.mode == "RGB" else source.convert("RGB")

        return Image.open(source).convert("RGB")

    @staticmethod
    def _luminance(color):
        def channel(value):
            value /= 255
            if value <= 0.04045:
                return value / 12.92
            return ((value + 0.055) / 1.055) ** 2.4

        r, g, b = (channel(float(v)) for v in color)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    @classmethod
    def _contrast(cls, a, b):
        high, low = sorted(
            (cls._luminance(a), cls._luminance(b)), reverse=True
        )
        return (high + 0.05) / (low + 0.05)

    def detect_text_colors(self, image, boxes, margin=4):
        """Retourne (couleur du texte, couleur du contour).

        boxes : liste de (x_min, y_min, x_max, y_max), une par ligne OCR.
        Le fond est mesuré juste autour de chaque ligne ; le texte est
        formé des pixels les plus éloignés de ce fond.
        """
        black, white = (0, 0, 0), (255, 255, 255)

        if image is None:
            return black, white

        letters, backgrounds = [], []

        for x_min, y_min, x_max, y_max in boxes:

            left = max(0, int(x_min) - margin)
            top = max(0, int(y_min) - margin)
            right = min(image.width, int(x_max) + margin)
            bottom = min(image.height, int(y_max) + margin)

            if right - left <= 2 * margin or bottom - top <= 2 * margin:
                continue

            area = np.asarray(
                image.crop((left, top, right, bottom)).convert("RGB"),
                dtype=np.float32
            )

            ring = np.ones(area.shape[:2], dtype=bool)
            ring[margin:-margin, margin:-margin] = False

            background = np.median(area[ring], axis=0)
            backgrounds.append(background)

            inside = area[margin:-margin, margin:-margin].reshape(-1, 3)
            distances = np.sqrt(((inside - background) ** 2).sum(axis=1))

            # Seuil relatif : écarte les contours, halos et ombres,
            # moins contrastés que les lettres elles-mêmes.
            threshold = max(60.0, 0.7 * np.percentile(distances, 95))
            letters.append(inside[distances >= threshold])

        if not backgrounds:
            return black, white

        background = tuple(
            int(v) for v in np.median(np.array(backgrounds), axis=0)
        )
        readable = max(
            (black, white),
            key=lambda c: self._contrast(c, background)
        )

        pixels = np.concatenate(letters)
        color = readable

        if len(pixels) >= 10:
            color = tuple(int(v) for v in np.median(pixels, axis=0))

            # Blancs et noirs légèrement grisés par l'anticrénelage
            if min(color) >= 200:
                color = white
            elif max(color) <= 55:
                color = black

        # Garde-fou : jamais de texte illisible sur son fond
        if self._contrast(color, background) < 3.0:
            color = readable

        outline = max(
            (black, white),
            key=lambda c: self._contrast(c, color)
        )

        return color, outline

    def fit_text(
        self,
        text,
        draw,
        box_width,
        box_height,
        start_size,
        min_size
    ):
        """Cherche la plus grande police dont le texte tient dans la zone.

        Recherche dichotomique : environ 8 essais au lieu de tester
        toutes les tailles une par une (jusqu'à plusieurs centaines).
        Retourne (police, lignes) ou (None, None) si rien ne tient.
        """

        def attempt(size):

            font = self.font_manager.get_font(size)

            lines = self.wrap_text(text, font, box_width, draw)

            line_bbox = draw.textbbox((0, 0), "Ag", font=font)
            line_height = (line_bbox[3] - line_bbox[1]) + 2

            total_height = len(lines) * line_height

            max_line_width = 0

            for line in lines:
                bbox = draw.textbbox((0, 0), line, font=font)
                max_line_width = max(max_line_width, bbox[2] - bbox[0])

            fits = (
                total_height <= box_height
                and max_line_width <= box_width
            )

            return fits, font, lines

        if start_size < min_size:
            return None, None

        # Cas fréquent : la taille de départ convient déjà
        fits, font, lines = attempt(start_size)

        if fits:
            return font, lines

        best = None
        low, high = min_size, start_size - 1

        while low <= high:

            middle = (low + high) // 2
            fits, font, lines = attempt(middle)

            if fits:
                best = (font, lines)
                low = middle + 1
            else:
                high = middle - 1

        if best is None:
            return None, None

        return best

    # ------------------------------------------------------------------
    # Mise en page : une taille de police commune par bulle
    # ------------------------------------------------------------------
    def _layout_at_size(self, text, draw, box_width, box_height, size):
        """Mise en page à une taille imposée (None si ça ne tient pas)."""

        font = self.font_manager.get_font(size)
        lines = self.wrap_text(text, font, box_width, draw)

        line_bbox = draw.textbbox((0, 0), "Ag", font=font)
        line_height = (line_bbox[3] - line_bbox[1]) + 2

        widest = max(
            (
                draw.textbbox((0, 0), line, font=font)[2]
                - draw.textbbox((0, 0), line, font=font)[0]
                for line in lines
            ),
            default=0
        )

        if len(lines) * line_height > box_height or widest > box_width:
            return None

        return font, lines

    @staticmethod
    def _font_size_of(font):
        return getattr(font, "size", None)

    def _same_bubble(self, a, b):
        """Deux unités sont dans la même bulle si elles se chevauchent
        horizontalement et si l'écart vertical est de l'ordre d'une ligne."""

        overlap_x = min(a["x2"], b["x2"]) - max(a["x1"], b["x1"])
        narrower = min(a["x2"] - a["x1"], b["x2"] - b["x1"])

        if narrower <= 0 or overlap_x < 0.5 * narrower:
            return False

        gap_y = max(a["y1"], b["y1"]) - min(a["y2"], b["y2"])
        max_gap = self.bubble_gap_ratio * max(a["size"], b["size"])

        return gap_y <= max_gap

    def _unify_bubble_sizes(self, units, draw):
        """Applique à chaque bulle la plus petite taille de ses groupes."""

        sizable = [
            u for u in units if u["size"] and not u.get("locked")
        ]

        parent = list(range(len(sizable)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i in range(len(sizable)):
            for j in range(i + 1, len(sizable)):
                if self._same_bubble(sizable[i], sizable[j]):
                    parent[find(i)] = find(j)

        clusters = {}

        for index, unit in enumerate(sizable):
            clusters.setdefault(find(index), []).append(unit)

        for cluster in clusters.values():

            if len(cluster) < 2:
                continue

            target = min(u["size"] for u in cluster)

            for unit in cluster:

                if unit["size"] == target:
                    continue

                layout = self._layout_at_size(
                    unit["text"],
                    draw,
                    unit["box_width"],
                    unit["box_height"],
                    target
                )

                if layout is not None:
                    unit["font"], unit["lines"] = layout
                    unit["size"] = target

    def render(
        self,
        image_path,
        items,
        output_path,
        padding=2,
        min_font_size=7,
        original_image_path=None,
        quality=DEFAULT_IMAGE_QUALITY
    ):

        self.last_skipped = []

        image = self._as_rgb_image(image_path)

        draw = ImageDraw.Draw(image)

        image_width, image_height = image.size

        rendered_groups = set()

        original_image = None

        if original_image_path is not None:
            original_image = self._as_rgb_image(original_image_path)

        # --- Passe 1 : une unité par groupe, avec sa taille idéale ----
        units = []

        for item in items:

            group_id = item.get("linguistic_group_id")

            if group_id is not None:

                if group_id in rendered_groups:
                    continue

                text = (
                    item.get("group_translated_text")
                    or item.get("translated_text")
                )

                if not text:
                    continue

                rendered_groups.add(group_id)

            else:

                text = item.get("translated_text")

                if not text:
                    continue

            group_bounds = (
                item.get("linguistic_bounds")
                or item.get("group_bounds")
            )

            if group_bounds:
                x_min = group_bounds["x_min"]
                y_min = group_bounds["y_min"]
                x_max = group_bounds["x_max"]
                y_max = group_bounds["y_max"]

            else:
                box = item.get("box")

                if not box:
                    continue

                x_min = min(point[0] for point in box)
                x_max = max(point[0] for point in box)

                y_min = min(point[1] for point in box)
                y_max = max(point[1] for point in box)

            # Les boîtes OCR de toutes les lignes du groupe
            boxes = []

            for other in items:

                same = (
                    other is item
                    or (
                        group_id is not None
                        and other.get("linguistic_group_id") == group_id
                    )
                )

                if same and other.get("box"):
                    xs = [point[0] for point in other["box"]]
                    ys = [point[1] for point in other["box"]]
                    boxes.append((min(xs), min(ys), max(xs), max(ys)))

            text_color, outline_color = self.detect_text_colors(
                original_image,
                boxes or [(x_min, y_min, x_max, y_max)]
            )

            x_min = max(0, int(x_min - padding))
            y_min = max(0, int(y_min - padding))
            x_max = min(image_width, int(x_max + padding))
            y_max = min(image_height, int(y_max + padding))

            box_width = x_max - x_min
            box_height = y_max - y_min

            if box_width <= 0 or box_height <= 0:
                continue

            override = item.get("font_size_override")

            if override:
                font_size = max(min_font_size, int(override))
            elif self.font_size_mode == "manual":
                font_size = max(min_font_size, int(self.font_size))
            else:
                font_size = max(min_font_size, int(box_height * 1.0))

            font, lines = self.fit_text(
                text,
                draw,
                box_width,
                box_height,
                font_size,
                min_font_size
            )

            if font is None:
                print(f"Texte ignoré : {text} (zone trop petite)")
                self.last_skipped.append(text)
                continue

            units.append({
                "text": text,
                "color": text_color,
                "outline": outline_color,
                "x1": x_min, "y1": y_min, "x2": x_max, "y2": y_max,
                "box_width": box_width,
                "box_height": box_height,
                "font": font,
                "lines": lines,
                "size": self._font_size_of(font),
                "locked": bool(override)
            })

        # --- Passe 2 : même taille pour toutes les parties d'une bulle -
        if self.unify_bubble_font and len(units) > 1:
            self._unify_bubble_sizes(units, draw)

        # --- Passe 3 : dessin -----------------------------------------
        for unit in units:

            font = unit["font"]

            line_bbox = draw.textbbox((0, 0), "Ag", font=font)
            line_height = (line_bbox[3] - line_bbox[1]) + 2

            total_height = len(unit["lines"]) * line_height

            current_y = (
                unit["y1"] + (unit["box_height"] - total_height) / 2
            )

            for line in unit["lines"]:

                text_bbox = draw.textbbox((0, 0), line, font=font)
                text_width = text_bbox[2] - text_bbox[0]

                x = unit["x1"] + (unit["box_width"] - text_width) / 2

                draw.text(
                    (x, current_y),
                    line,
                    fill=unit["color"],
                    font=font,
                    stroke_width=max(1, round((unit["size"] or 14) / 14)),
                    stroke_fill=unit["outline"]
                )

                current_y += line_height

        save_image(
            image, output_path, quality, self.png_compress_level
        )

        print(f"{len(units)} texte(s) inséré(s).")
        print(f"Image enregistrée : {output_path}")

        return image