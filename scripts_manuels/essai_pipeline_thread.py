from PySide6.QtCore import QThread
from core.pipeline import TranslationPipeline


class PipelineThread(QThread):

    def run(self):
        print("[THREAD] Initialisation du pipeline...", flush=True)

        pipeline = TranslationPipeline()

        print("[THREAD] Pipeline initialise.", flush=True)

        print("[THREAD] Debut OCR...", flush=True)

        results = pipeline.detector.extract_text("./samples/0091.jpg")

        print(
            "[THREAD] OCR termine :",
            len(results),
            "textes detectes.",
            flush=True
        )


thread = PipelineThread()

print("[MAIN] Demarrage...", flush=True)

thread.start()
thread.wait()

print("[MAIN] Test termine.", flush=True)
