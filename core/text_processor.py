
import re
import math

class TextProcessor:

    
    def classify_text(self, text):

        normalized = text.strip().upper()

        if not normalized:
            return "other"

        sound_effects = {
            "THROB", "BOOM", "CRASH", "BANG",
            "POW", "WHOOSH", "SLAM", "THUD",
            "CLICK", "TAP", "GASP", "SIGH",
            "SPLASH", "SMASH", "KNOCK", "RUSTLE",
            "PANT", "SOB", "WHAM", "CLANG"
        }

        title_patterns = [
            r"^CHAPTER\s+\d+",
            r"^EPISODE\s+\d+",
            r"^VOLUME\s+\d+",
            r"^PROLOGUE$",
            r"^EPILOGUE$",
            r"^CHAPTER\s+[IVXLCDM]+$"
        ]

        if any(
            re.match(pattern, normalized)
            for pattern in title_patterns
        ):
            return "title"

        document_patterns = [
            r"\bADMISSION LETTER\b",
            r"\bACCEPTANCE LETTER\b",
            r"\bAPPLICATION FORM\b",
            r"\bCERTIFICATE\b",
            r"\bDIPLOMA\b",
            r"\bCONTRACT\b",
            r"\bIDENTITY CARD\b",
            r"\bPASSPORT\b",
            r"\bREPORT CARD\b",
            r"\bTRANSCRIPT\b"
        ]

        if any(
            re.search(pattern, normalized)
            for pattern in document_patterns
        ):
            return "document"

        narration_patterns = [
            r"^THE NEXT (DAY|MORNING|NIGHT)",
            r"^A FEW (DAYS|HOURS|MOMENTS) LATER",
            r"^MEANWHILE\b",
            r"^SOMEWHERE\b",
            r"^AFTER A WHILE\b",
            r"^LATER THAT (DAY|NIGHT|EVENING)"
        ]

        if any(
            re.search(pattern, normalized)
            for pattern in narration_patterns
        ):
            return "narration"

        if (
            normalized in sound_effects
            or self.looks_like_sound_effect(text)
        ):
            return "sound_effect"

        words = re.findall(r"[A-Z]+", normalized)

        if not words:
            return "other"

        dialogue_patterns = [
            r"^(WHAT|WHY|WHEN|WHERE|WHO|HOW)\b.*\?",
            r"^(YES|NO|OKAY|OK|SURE|PLEASE)\b",
            r"^(HEY|STOP|WAIT|LISTEN|LOOK)\b",
            r"^(I|YOU|WE|THEY)\s+(AM|ARE|WILL|CAN|DO|DID|HAVE)\b.*[!?]$"
        ]

        if any(
            re.search(pattern, normalized)
            for pattern in dialogue_patterns
        ):
            return "dialogue"

        if len(words) <= 2:
            return "other"

        return "other"


    # Onomatopées / idéophones : ils ne sont ni traduits ni effacés.
    EXTRA_SOUND_EFFECTS = {
        "THUMP", "BAM", "BAMM", "BZZ", "BUZZ", "CREAK", "CRACK", "CRUNCH",
        "DING", "DONG", "FLASH", "FWOOSH", "GRR", "GULP", "HMM", "HMPH",
        "HUFF", "KRAK", "PLOP", "POP", "RING", "RUMBLE", "SCREECH", "SHH",
        "SLASH", "SLURP", "SNAP", "SPLAT", "SWISH", "SWOOSH", "TCH", "THWACK",
        "TICK", "TOCK", "TSK", "VROOM", "WHIRR", "ZAP", "ZOOM"
    }

    _SOUND_SCRIPTS = (
        "\u3040-\u30ff"      # hiragana + katakana
        "\uac00-\ud7af"      # syllabes hangul
    )

    def looks_like_sound_effect(self, text):
        """Détecte les cas SÛRS d'onomatopées, sans IA.

        Les autres (la majorité, surtout en japonais, coréen et chinois)
        sont signalés par l'IA lors de la traduction du chapitre.
        """

        compact = re.sub(r"[\s!?.,~…ー\-♪♡★☆·・]+", "", text)

        if not compact:
            return False

        upper = compact.upper()

        if upper in self.EXTRA_SOUND_EFFECTS:
            return True

        words = text.split()

        # Lettres latines étirées : BOOOM, KRAAAK, SSSH...
        if (
            len(words) <= 2
            and re.fullmatch(r"[A-Za-z]+", compact)
            and re.search(r"([A-Za-z])\1{2,}", compact)
        ):
            return True

        # Kana / hangul : un même signe 3 fois (ドドド, 쿵쿵쿵) ou une
        # courte syllabe répétée (쿵쿵, 두근두근, ゴゴ)
        if re.fullmatch(f"[{self._SOUND_SCRIPTS}]+", compact):

            if re.search(r"(.)\1{2,}", compact):
                return True

            if len(compact) <= 8 and re.fullmatch(r"(.{1,3})\1+", compact):
                return True

        return False

    def group_nearby_texts(self, processed_texts, threshold=60):

        groups = []
        visited = set()

        for item in processed_texts:

            if item["id"] in visited:
                continue

            group = []
            stack = [item]

            while stack:

                current = stack.pop()

                if current["id"] in visited:
                    continue

                visited.add(current["id"])
                group.append(current["id"])

                for other in processed_texts:

                    if other["id"] in visited:
                        continue

                    distance = math.hypot(
                        current["geometry"]["center_x"]
                        - other["geometry"]["center_x"],

                        current["geometry"]["center_y"]
                        - other["geometry"]["center_y"]
                    )

                    if distance <= threshold:
                        stack.append(other)

            groups.append(group)

        return groups

    
    def process(self, ocr_results, image_width, image_height):

        processed_texts = []

        for index, item in enumerate(ocr_results, start=1):

            text = item.get("text", "").strip()

            if not text:
                continue

            box = item.get("box", [])

            if not box:
                continue

            x_min = min(point[0] for point in box)
            x_max = max(point[0] for point in box)

            y_min = min(point[1] for point in box)
            y_max = max(point[1] for point in box)

            width = x_max - x_min
            height = y_max - y_min

            if width <= 0 or height <= 0:
                continue

            aspect_ratio = width / height

            # Statistiques textuelles
            text_length = len(text)
            word_count = len(text.split())
            character_count = len(text.replace(" ", ""))

            # Estimation de la taille de police en pixels
            font_size_estimate = height

            # Dimensions relatives à l'image
            relative_width = width / image_width
            relative_height = height / image_height
            
            # Calcul de l'angle du texte
            dx = box[1][0] - box[0][0]
            dy = box[1][1] - box[0][1]

            angle = math.degrees(
                math.atan2(-dy, dx)
            )

            center_x = (x_min + x_max) / 2
            center_y = (y_min + y_max) / 2

            relative_area = (
                (width * height) /
                (image_width * image_height)
            )

            # Position horizontale
            relative_x = center_x / image_width

            if relative_x < 1/3:
                horizontal_position = "left"
            elif relative_x < 2/3:
                horizontal_position = "center"
            else:
                horizontal_position = "right"


            # Position verticale
            relative_y = center_y / image_height

            if relative_y < 1/3:
                vertical_position = "top"
            elif relative_y < 2/3:
                vertical_position = "middle"
            else:
                vertical_position = "bottom"

            category = self.classify_text(text)

            needs_ai_classification = category not in {
                "sound_effect",
                "title",
                "document",
                "narration"
            }

            processed_texts.append({
                "id": index,
                "original_text": text,
                "translated_text": None,
                "category": category,
                "classification_pending": needs_ai_classification,
                "classification_source": "python",
                "confidence": item.get("confidence", 0.0),
                "text_length": text_length,
                "word_count": word_count,
                "character_count": character_count,
                "font_size_estimate": font_size_estimate,
                "box": box,

                "geometry": {
                    "width": width,
                    "height": height,
                    "aspect_ratio": round(aspect_ratio, 3),
                    "angle": round(angle, 2),
                    "center_x": round(center_x, 2),
                    "center_y": round(center_y, 2),
                    "relative_area": round(relative_area, 6),   
                    "horizontal_position": horizontal_position,
                    "vertical_position": vertical_position,
                    "relative_width": round(relative_width, 6),
                    "relative_height": round(relative_height, 6)
                },

                "status": "pending"
            })

        # Analyse de proximité entre les textes
        for current in processed_texts:

            nearest_text = None
            nearest_distance = None

            for other in processed_texts:

                if current["id"] == other["id"]:
                    continue

                dx = (
                    current["geometry"]["center_x"]
                    - other["geometry"]["center_x"]
                )

                dy = (
                    current["geometry"]["center_y"]
                    - other["geometry"]["center_y"]
                )

                distance = math.hypot(dx, dy)

                if (
                    nearest_distance is None
                    or distance < nearest_distance
                ):
                    nearest_distance = distance
                    nearest_text = other

            if nearest_text is not None:

                current["proximity"] = {
                    "nearest_text_id": nearest_text["id"],
                    "nearest_distance": round(
                        nearest_distance, 2
                    ),
                    "relative_distance": round(
                        nearest_distance /
                        math.hypot(image_width, image_height),
                        6
                    )
                }

            else:
                current["proximity"] = None

        # Détermination de l'ordre de lecture
        reading_order = sorted(
            processed_texts,
            key=lambda item: (
                item["geometry"]["center_y"],
                item["geometry"]["center_x"]
            )
        )

        for order, item in enumerate(reading_order, start=1):
            item["reading_order"] = order

        # Regroupement des textes proches
        groups = self.group_nearby_texts(
            processed_texts,
            threshold=60
        )

        for group_id, group in enumerate(groups, start=1):

            text_count = len(group)

            categories = [
                item["category"]
                for item in processed_texts
                if item["id"] in group
            ]

            group_category = max(
                set(categories),
                key=categories.count
            )

            group_items = [
                item
                for item in processed_texts
                if item["id"] in group
            ]

            group_center_x = sum(
                item["geometry"]["center_x"]
                for item in group_items
            ) / text_count

            group_center_y = sum(
                item["geometry"]["center_y"]
                for item in group_items
            ) / text_count

            group_center = {
                "x": round(group_center_x, 2),
                "y": round(group_center_y, 2)
            }

            # Angle moyen du groupe
            group_angle = round(
                sum(
                    item["geometry"]["angle"]
                    for item in group_items
                ) / text_count,
                2
            )

            # Variation des angles dans le groupe
            angles = [
                item["geometry"]["angle"]
                for item in group_items
            ]

            group_angle_variation = round(
                max(angles) - min(angles),
                2
            )

            # Position horizontale du groupe
            relative_group_x = group_center_x / image_width

            if relative_group_x < 1/3:
                group_horizontal_position = "left"
            elif relative_group_x < 2/3:
                group_horizontal_position = "center"
            else:
                group_horizontal_position = "right"


            # Position verticale du groupe
            relative_group_y = group_center_y / image_height

            if relative_group_y < 1/3:
                group_vertical_position = "top"
            elif relative_group_y < 2/3:
                group_vertical_position = "middle"
            else:
                group_vertical_position = "bottom"


            group_position = {
                "horizontal": group_horizontal_position,
                "vertical": group_vertical_position
            }

            group_bounds = {
                "x_min": min(
                    min(point[0] for point in item["box"])
                    for item in group_items
                ),

                "y_min": min(
                    min(point[1] for point in item["box"])
                    for item in group_items
                ),

                "x_max": max(
                    max(point[0] for point in item["box"])
                    for item in group_items
                ),

                "y_max": max(
                    max(point[1] for point in item["box"])
                    for item in group_items
                )
            }

            group_width = (
                group_bounds["x_max"]
                - group_bounds["x_min"]
            )

            group_height = (
                group_bounds["y_max"]
                - group_bounds["y_min"]
            )

            group_geometry = {
                "width": group_width,
                "height": group_height,
                "area": group_width * group_height,
                "aspect_ratio": round(
                    group_width / group_height, 3
                ),
                "angle": group_angle
            }

            # Densité des textes dans le groupe
            total_text_area = sum(
                item["geometry"]["width"]
                * item["geometry"]["height"]
                for item in group_items
            )

            text_density = round(
                total_text_area /
                (group_width * group_height),
                4
            )

            # Espacement moyen entre les textes du groupe
            ordered_group_items = sorted(
                group_items,
                key=lambda item: (
                    item["geometry"]["center_y"],
                    item["geometry"]["center_x"]
                )
            )

            spacing_distances = []

            for i in range(len(ordered_group_items) - 1):

                current = ordered_group_items[i]
                following = ordered_group_items[i + 1]

                distance = math.hypot(
                    current["geometry"]["center_x"]
                    - following["geometry"]["center_x"],

                    current["geometry"]["center_y"]
                    - following["geometry"]["center_y"]
                )

                spacing_distances.append(distance)

            group_spacing = (
                round(
                    sum(spacing_distances) /
                    len(spacing_distances),
                    2
                )
                if spacing_distances
                else None
            )


            # Orientation du groupe
            if group_width > group_height * 1.2:
                group_orientation = "horizontal"

            elif group_height > group_width * 1.2:
                group_orientation = "vertical"

            else:
                group_orientation = "square"

            group_relative_area = round(
                (group_width * group_height) /
                (image_width * image_height),
                6
            )

            for item in processed_texts:

                if item["id"] in group:

                    item["group_id"] = group_id
                    item["text_count"] = text_count
                    item["group_category"] = group_category
                    item["group_center"] = group_center
                    item["group_bounds"] = group_bounds
                    item["group_geometry"] = group_geometry
                    item["group_position"] = group_position
                    item["group_relative_area"] = group_relative_area
                    item["group_orientation"] = group_orientation
                    item["group_angle"] = group_angle
                    item["text_density"] = text_density
                    item["group_spacing"] = group_spacing
                    item["group_angle_variation"] = group_angle_variation

        return processed_texts