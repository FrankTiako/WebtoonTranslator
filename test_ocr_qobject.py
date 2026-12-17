
import sys

from PySide6.QtCore import (
    QObject,
    QThread,
    Signal,
    Slot,
    QCoreApplication
)

from ocr.detector import TextDetector


class OCRWorker(QObject):

    ready_signal = Signal()
    finished_signal = Signal(int)
    error_signal = Signal(str)

    def __init__(self):
        super().__init__()
        self.detector = None

    @Slot()
    def initialize(self):
        try:
            print("[WORKER] Initialisation OCR...", flush=True)

            self.detector = TextDetector()

            print("[WORKER] OCR prêt.", flush=True)
            self.ready_signal.emit()

        except Exception as error:
            self.error_signal.emit(str(error))

    @Slot(str)
    def process(self, image_path):
        try:
            print("[WORKER] Début du traitement...", flush=True)

            results = self.detector.extract_text(image_path)

            print("[WORKER] OCR terminé.", flush=True)
            self.finished_signal.emit(len(results))

        except Exception as error:
            self.error_signal.emit(str(error))


class Controller(QObject):

    request_signal = Signal(str)

    def __init__(self, app):
        super().__init__()

        self.app = app
        self.thread = QThread()

        self.worker = OCRWorker()
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.initialize)

        self.worker.ready_signal.connect(self.start_test)
        self.request_signal.connect(self.worker.process)

        self.worker.finished_signal.connect(self.on_finished)
        self.worker.error_signal.connect(self.on_error)

        self.thread.finished.connect(self.worker.deleteLater)

    @Slot()
    def start_test(self):
        print("[MAIN] Envoi de la demande au worker...", flush=True)

        self.request_signal.emit("./samples/0091.jpg")

    @Slot(int)
    def on_finished(self, count):
        print(f"[MAIN] OCR réussi : {count} textes détectés.", flush=True)
        self.stop()

    @Slot(str)
    def on_error(self, error):
        print("[MAIN] Erreur :", error, flush=True)
        self.stop()

    def stop(self):
        self.thread.quit()
        self.thread.wait()
        self.app.quit()


if __name__ == "__main__":

    app = QCoreApplication(sys.argv)

    controller = Controller(app)

    print("[MAIN] Démarrage du thread...", flush=True)

    controller.thread.start()

    app.exec()

    print("[MAIN] Test terminé.", flush=True)
