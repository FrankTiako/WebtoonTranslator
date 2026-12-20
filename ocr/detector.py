import os
from pathlib import Path

import cv2
from paddleocr import PaddleOCR


# Langue choisie dans l'interface -> code de langue de PaddleOCR
OCR_LANGUAGE_CODES = {
    "English": "en",
    "French": "fr",
    "German": "german",
    "Spanish": "es",
    "Italian": "it",
    "Japanese": "japan",
    "Korean": "korean",
    "Chinese": "ch"
}


def ocr_language_code(language):
    """Retourne le code PaddleOCR d'une langue (« Korean » -> « korean »).

    Un code PaddleOCR déjà valide (« en », « korean »...) est accepté tel quel.
    """

    if language in OCR_LANGUAGE_CODES:
        return OCR_LANGUAGE_CODES[language]

    if language in OCR_LANGUAGE_CODES.values():
        return language

    raise ValueError(f"Langue OCR non prise en charge : {language}")


class TextDetector:

    def __init__(
        self,
        tile_height=1500,
        overlap=180,
        fast_detection=True,
        cpu_threads=None,
        language="English"
    ):
        """
        tile_height : hauteur maximale d'une tuile envoyée à l'OCR (pixels).
        overlap     : chevauchement entre deux tuiles. Il doit être plus
                      grand que la hauteur de la plus grande ligne de texte,
                      sinon une ligne pourrait être coupée sans être
                      retrouvée entière dans la tuile voisine.
        fast_detection : utilise le modèle de détection « mobile », plus
                      léger et nettement plus rapide sur CPU.
        cpu_threads : nombre de threads CPU (par défaut : jusqu'à 8).
        language    : langue du texte à lire (« English », « Korean »...).
                      Une instance de TextDetector lit UNE langue ; le
                      pipeline en crée une par langue, à la demande.
        """

        if overlap >= tile_height:
            raise ValueError("overlap doit être inférieur à tile_height.")

        self.language = language
        self.lang_code = ocr_language_code(language)

        print(f"Initialisation du détecteur OCR ({language})...")

        self.tile_height = tile_height
        self.overlap = overlap
        self.edge_margin = 4

        self.image_width = 0
        self.image_height = 0

        base_options = {
            "lang": self.lang_code,
            "use_doc_orientation_classify": False,
            "use_doc_unwarping": False,
            "use_textline_orientation": False
        }

        speed_options = {
            "cpu_threads": cpu_threads or min(8, os.cpu_count() or 4)
        }

        if fast_detection:
            speed_options["text_detection_model_name"] = (
                "PP-OCRv5_mobile_det"
            )

        try:
            self.ocr = PaddleOCR(**base_options, **speed_options)

        except Exception as error:

            # Une option inconnue de ta version de PaddleOCR ne doit pas
            # empêcher le programme de démarrer.
            print(
                f"Options rapides refusées ({error}). "
                "Configuration standard utilisée."
            )

            self.ocr = PaddleOCR(**base_options)

        print(f"Détecteur OCR prêt ({language}).")

    # ------------------------------------------------------------------
    # OCR d'un tableau d'image (une tuile)
    # ------------------------------------------------------------------
    def _ocr_array(self, image_array):

        results = self.ocr.predict(image_array)

        items = []

        for page in results:

            data = page.json

            if callable(data):
                data = data()

            data = data.get("res", data)

            texts = data.get("rec_texts", [])
            scores = data.get("rec_scores", [])
            boxes = data.get("rec_polys", [])

            for text, score, box in zip(texts, scores, boxes):

                items.append({
                    "text": text,
                    "confidence": float(score),
                    "box": box.tolist() if hasattr(box, "tolist") else box
                })

        return items

    # ------------------------------------------------------------------
    # Découpage en tuiles
    # ------------------------------------------------------------------
    def _compute_tiles(self, height):

        tiles = []
        y_start = 0

        while True:

            y_end = min(y_start + self.tile_height, height)
            tiles.append((y_start, y_end))

            if y_end >= height:
                break

            y_start = y_end - self.overlap

        return tiles

    # ------------------------------------------------------------------
    # Outils géométriques
    # ------------------------------------------------------------------
    @staticmethod
    def _bounds(box):

        xs = [point[0] for point in box]
        ys = [point[1] for point in box]

        return min(xs), min(ys), max(xs), max(ys)

    def _overlap_ratio(self, box_a, box_b):
        """Intersection divisée par l'aire de la plus petite boîte."""

        ax1, ay1, ax2, ay2 = self._bounds(box_a)
        bx1, by1, bx2, by2 = self._bounds(box_b)

        inter_w = min(ax2, bx2) - max(ax1, bx1)
        inter_h = min(ay2, by2) - max(ay1, by1)

        if inter_w <= 0 or inter_h <= 0:
            return 0.0

        area_a = (ax2 - ax1) * (ay2 - ay1)
        area_b = (bx2 - bx1) * (by2 - by1)

        smallest = min(area_a, area_b)

        if smallest <= 0:
            return 0.0

        return (inter_w * inter_h) / smallest

    def _remove_duplicates(self, items, threshold=0.5):
        """Garde la meilleure détection quand deux boîtes se recouvrent."""

        kept = []

        for item in sorted(
            items,
            key=lambda element: element["confidence"],
            reverse=True
        ):

            is_duplicate = any(
                self._overlap_ratio(item["box"], other["box"]) > threshold
                for other in kept
            )

            if not is_duplicate:
                kept.append(item)

        return kept

    # ------------------------------------------------------------------
    # Extraction principale
    # ------------------------------------------------------------------
    def extract_text(self, image_path):

        image_path = Path(image_path)

        if not image_path.exists():
            raise FileNotFoundError(
                f"Image introuvable : {image_path}"
            )

        image = cv2.imread(str(image_path))

        if image is None:
            raise ValueError(
                f"Impossible de lire l'image : {image_path}"
            )

        image_height, image_width = image.shape[:2]

        tiles = self._compute_tiles(image_height)

        print(
            f"[OCR] Image {image_width}x{image_height} : "
            f"{len(tiles)} tuile(s).",
            flush=True
        )

        all_items = []

        for index, (y_start, y_end) in enumerate(tiles):

            tile = image[y_start:y_end]
            tile_h = y_end - y_start

            is_first = index == 0
            is_last = index == len(tiles) - 1

            for item in self._ocr_array(tile):

                _, local_y_min, _, local_y_max = self._bounds(item["box"])

                # Une ligne qui touche un bord artificiel de la tuile peut
                # être coupée : on l'ignore, la tuile voisine la voit
                # entière grâce au chevauchement.
                touches_top = (
                    not is_first and local_y_min <= self.edge_margin
                )
                touches_bottom = (
                    not is_last
                    and local_y_max >= tile_h - self.edge_margin
                )

                if touches_top or touches_bottom:
                    continue

                # Retour aux coordonnées de l'image complète
                item["box"] = [
                    [point[0], point[1] + y_start]
                    for point in item["box"]
                ]

                all_items.append(item)

        if len(tiles) > 1:

            all_items = self._remove_duplicates(all_items)

            all_items.sort(
                key=lambda element: (
                    self._bounds(element["box"])[1],
                    self._bounds(element["box"])[0]
                )
            )

        self.image_width = image_width
        self.image_height = image_height

        return all_items