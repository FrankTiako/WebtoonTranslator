
import sys

from PySide6.QtCore import QThread, QCoreApplication

from ocr.detector import TextDetector


class OCRThread(QThread):

    def run(self):

        try:
            print("[THREAD] Initialisation OCR...", flush=True)

            detector = TextDetector()

            print("[THREAD] Début OCR...", flush=True)

            results = detector.extract_text("./samples/0091.jpg")

            print(
                f"[THREAD] OCR terminé : {len(results)} textes.",
                flush=True
            )

        except Exception as error:
            print("[THREAD] Erreur :", error, flush=True)


if __name__ == "__main__":

    app = QCoreApplication(sys.argv)

    thread = OCRThread()

    thread.finished.connect(app.quit)

    print("[MAIN] Démarrage...", flush=True)

    thread.start()

    app.exec()

    thread.wait()

    print("[MAIN] Test terminé.", flush=True)
