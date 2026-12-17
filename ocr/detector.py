
from email.mime import image

from paddleocr import PaddleOCR
from pathlib import Path
import cv2


class TextDetector:

    def __init__(self):
        print("Initialisation du détecteur OCR...")

        self.ocr = PaddleOCR(
            lang="en",
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False
        )

        print("Détecteur OCR prêt.")

    def extract_text(self, image_path):

        image_path = Path(image_path)

        if not image_path.exists():
            raise FileNotFoundError(
                f"Image introuvable : {image_path}"
            )

        image = cv2.imread(str(image_path))
        print("[OCR DEBUG] Image chargée avec OpenCV.", flush=True)

        if image is None:
            raise ValueError(
                f"Impossible de lire l'image : {image_path}"
            )

        image_height, image_width = image.shape[:2]

        print("[OCR DEBUG] Début de PaddleOCR.predict()", flush=True)

        results = self.ocr.predict(str(image_path))

        print("[OCR DEBUG] PaddleOCR.predict() terminé.", flush=True)

        extracted_data = []

        for page in results:

            data = page.json

            if callable(data):
                data = data()

            data = data.get("res", data)

            texts = data.get("rec_texts", [])
            scores = data.get("rec_scores", [])
            boxes = data.get("rec_polys", [])

            for text, score, box in zip(
                texts, scores, boxes
            ):

                extracted_data.append({
                    "text": text,
                    "confidence": float(score),
                    "box": box.tolist()
                    if hasattr(box, "tolist")
                    else box
                })

        self.image_width = image_width
        self.image_height = image_height

        return extracted_data
