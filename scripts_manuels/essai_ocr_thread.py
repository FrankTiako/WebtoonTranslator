from PySide6.QtCore import QThread
from ocr.detector import TextDetector


class OCRThread(QThread):

    def __init__(self, image_path):
        super().__init__()
        self.image_path = image_path

    def run(self):
        print("[THREAD] Initialisation OCR...", flush=True)

        detector = TextDetector()

        print("[THREAD] Debut OCR...", flush=True)

        results = detector.extract_text(self.image_path)

        print(
            "[THREAD] OCR termine :",
            len(results),
            "textes detectes.",
            flush=True
        )


image_path = input("Chemin complet de 0091.jpg : ")

thread = OCRThread(image_path)

print("[MAIN] Demarrage du thread...", flush=True)

thread.start()
thread.wait()

print("[MAIN] Test termine.", flush=True)