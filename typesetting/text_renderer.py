
from PIL import Image, ImageDraw

from typesetting.font_manager import FontManager


class TextRenderer:

    def __init__(self, font_path=None, font_size=20, font_size_mode="automatic"):
        self.font_manager = FontManager(font_path)
        self.font_size = font_size
        self.font_size_mode = font_size_mode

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

    def detect_text_color(self, image, bounds):
        if image is None:
            return (0, 0, 0)

        x_min, y_min, x_max, y_max = map(int, bounds)

        crop = image.crop((
            max(0, x_min),
            max(0, y_min),
            min(image.width, x_max),
            min(image.height, y_max)
        )).convert("RGB")

        pixels = list(crop.getdata())

        if not pixels:
            return (0, 0, 0)

        from collections import Counter
        from statistics import median

        # Estimer la couleur dominante de l'arrière-plan
        background = (
            median([p[0] for p in pixels]),
            median([p[1] for p in pixels]),
            median([p[2] for p in pixels])
        )

        # Isoler les pixels suffisamment différents du fond
        candidates = []

        for color in pixels:
            distance = sum(
                (color[i] - background[i]) ** 2
                for i in range(3)
            ) ** 0.5

            if distance > 60:
                candidates.append(
                    tuple((channel // 16) * 16 for channel in color)
                )

        if not candidates:
            return (0, 0, 0)

        return Counter(candidates).most_common(1)[0][0]

    def render(
        self,
        image_path,
        items,
        output_path,
        padding=2,
        min_font_size=7,
        original_image_path=None
    ):

        image = Image.open(image_path).convert("RGB")

        draw = ImageDraw.Draw(image)

        image_width, image_height = image.size

        rendered_count = 0

        rendered_groups = set()

        original_image = None

        if original_image_path:
            original_image = Image.open(
                original_image_path
            ).convert("RGB")

        for item in items:

            group_id = item.get("linguistic_group_id")

            if group_id is not None:

                # Ignorer un groupe déjà traité
                if group_id in rendered_groups:
                    continue

                # Récupérer la traduction complète du groupe
                text = (
                    item.get("group_translated_text")
                    or item.get("translated_text")
                )

                if not text:
                    continue

                rendered_groups.add(group_id)

            else:

                # Texte indépendant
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
                # Sinon, utiliser la zone individuelle du texte
                box = item.get("box")

                if not box:
                    continue

                x_min = min(point[0] for point in box)
                x_max = max(point[0] for point in box)

                y_min = min(point[1] for point in box)
                y_max = max(point[1] for point in box)

            # Détecter la couleur du texte dans l'image originale
            text_color = self.detect_text_color(
                original_image,
                (x_min, y_min, x_max, y_max)
            )

            # Petite marge autour de la zone
            x_min = max(0, int(x_min - padding))
            y_min = max(0, int(y_min - padding))

            x_max = min(
                image_width,
                int(x_max + padding)
            )

            y_max = min(
                image_height,
                int(y_max + padding)
            )

            box_width = x_max - x_min
            box_height = y_max - y_min
            

            if box_width <= 0 or box_height <= 0:
                continue

            # Recherche de la taille de police adaptée
            if self.font_size_mode == "manual":
                font_size = max(
                    min_font_size,
                    int(self.font_size)
                )
            else:
                font_size = max(
                    min_font_size,
                    int(box_height * 1.0)
                )

            selected_font = None
            selected_lines = None

            while font_size >= min_font_size:

                font = self.font_manager.get_font(
                    font_size
                )

                lines = self.wrap_text(
                    text,
                    font,
                    box_width,
                    draw
                )

                line_bbox = draw.textbbox(
                    (0, 0),
                    "Ag",
                    font=font
                )

                line_height = (
                    line_bbox[3] - line_bbox[1]
                ) + 2

                total_height = (
                    len(lines) * line_height
                )

                line_widths = []

                for line in lines:
                    bbox = draw.textbbox(
                        (0, 0),
                        line,
                        font=font
                    )

                    line_widths.append(bbox[2] - bbox[0])

                max_line_width = max(line_widths, default=0)

                if (
                    total_height <= box_height
                    and max_line_width <= box_width
                ):

                    selected_font = font
                    selected_lines = lines
                    break

                font_size -= 1

            if selected_font is None:
                print(
                    f"Texte ignoré : {text} "
                    f"(zone trop petite)"
                )
                continue

            # Centrage horizontal et vertical
            line_bbox = draw.textbbox(
                (0, 0),
                "Ag",
                font=selected_font
            )

            line_height = (
                line_bbox[3] - line_bbox[1]
            ) + 2

            total_height = (
                len(selected_lines) * line_height
            )

            current_y = (
                y_min + (box_height - total_height) / 2
            )

            for line in selected_lines:

                text_bbox = draw.textbbox(
                    (0, 0),
                    line,
                    font=selected_font
                )

                text_width = (
                    text_bbox[2] - text_bbox[0]
                )

                x = (
                    x_min
                    + (box_width - text_width) / 2
                )

                draw.text(
                    (x, current_y),
                    line,
                    fill=text_color,
                    font=selected_font
                )

                current_y += line_height

            rendered_count += 1

        image.save(output_path)

        print(
            f"{rendered_count} texte(s) inséré(s)."
        )

        print(f"Image enregistrée : {output_path}")

        return image
