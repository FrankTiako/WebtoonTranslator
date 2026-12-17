
from PySide6.QtCore import QThread, Signal
from queue import Queue

from paddle import mode

from core.pipeline import TranslationPipeline
from pathlib import Path


class TranslationWorker(QThread):

    finished_signal = Signal(str)
    error_signal = Signal(str)
    ready_signal = Signal()
    progress_signal = Signal(int, int, str)
    chapter_finished_signal = Signal(str)
    chapter_report_signal = Signal(int, int, str)
    batch_finished_signal = Signal(int, int, int, int, str)
    batch_progress_signal = Signal(int, int, int, int)

    def __init__(self, font_path=None, font_size=20, font_size_mode="automatic"):
        super().__init__()

        self.font_path = font_path
        self.font_size = font_size
        self.font_size_mode = font_size_mode
        self.pipeline = None
        self.tasks = Queue()

    def update_font(self, font_path):
        self.tasks.put(("font", font_path, None, None, None))

    def update_font_size(self, font_size):
        self.tasks.put(("font_size", font_size, None, None, None))

    def update_font_size_mode(self, mode):
        self.tasks.put(("font_size_mode", mode, None, None, None))

    def submit(self, image_path, source_language, target_language, output_dir):

        self.tasks.put((
            "single",
            image_path,
            source_language,
            target_language,
            output_dir
        ))

    def submit_chapter(self, image_paths, source_language, target_language, output_dir):

        self.tasks.put((
            "chapter",
            image_paths,
            source_language,
            target_language,
            output_dir
        ))

    def submit_batch(self, chapters, source_language, target_language, output_dir):

        self.tasks.put((
            "batch",
            chapters,
            source_language,
            target_language,
            output_dir
        ))

    def stop(self):

        self.tasks.put(None)
        self.wait()

    def run(self):

        try:
            print("Initialisation du worker...", flush=True)

            self.pipeline = TranslationPipeline(
                font_path=self.font_path,
                font_size=self.font_size,
                font_size_mode=self.font_size_mode
            )

            print("Worker prêt.", flush=True)

            self.ready_signal.emit()

        except Exception as error:
            self.error_signal.emit(str(error))
            return

        while True:

            task = self.tasks.get()

            if task is None:
                break

            task_type, data, source_language, target_language, output_dir = task

            try:

                if task_type == "font":

                    self.pipeline.text_renderer.font_manager.font_path = data
                    self.font_path = data

                elif task_type == "font_size":

                    self.pipeline.text_renderer.font_size = data
                    self.font_size = data

                elif task_type == "font_size_mode":
                    self.pipeline.text_renderer.font_size_mode = data
                    self.font_size_mode = data

                elif task_type == "single":

                    result = self.pipeline.process_image(
                        data,
                        source_language=source_language,
                        target_language=target_language,
                        output_dir=output_dir
                    )

                    self.finished_signal.emit(str(result))

                elif task_type == "chapter":

                    total = len(data)
                    last_result = ""

                    successful = 0
                    failed = []

                    for index, image_path in enumerate(data, start=1):

                        print(
                            f"Traduction de l'image {index}/{total} : {image_path}",
                            flush=True
                        )

                        try:

                            result = self.pipeline.process_image(
                                image_path,
                                source_language=source_language,
                                target_language=target_language,
                                output_dir=output_dir
                            )

                            successful += 1
                            last_result = str(result)

                        except Exception as error:

                            failed.append({
                                "image": str(image_path),
                                "error": str(error)
                            })

                            print(
                                f"ERREUR sur {image_path} : {error}",
                                flush=True
                            )

                        self.progress_signal.emit(
                            index,
                            total,
                            last_result
                        )

                    failed_details = "\n".join(
                        f"- {item['image']} : {item['error']}"
                        for item in failed
                    )

                    if not failed_details:
                        failed_details = "Aucune erreur."

                    self.chapter_report_signal.emit(
                        successful,
                        len(failed),
                        failed_details
                    )

                    self.chapter_finished_signal.emit(last_result)

                elif task_type == "batch":

                    total_chapters = len(data)
                    successful_chapters = 0
                    failed_chapters = []
                    total_images = sum(len(chapter) for chapter in data)
                    processed_images = 0

                    total_successful_images = 0
                    total_failed_images = 0

                    for chapter_index, chapter_images in enumerate(data, start=1):

                        chapter_name = Path(chapter_images[0]).parent.name

                        chapter_output_dir = Path(output_dir) / chapter_name
                        chapter_output_dir.mkdir(parents=True, exist_ok=True)
                        print(
                            f"\nTraitement du chapitre {chapter_index}/{total_chapters}",
                            flush=True
                        )

                        chapter_successful = 0
                        chapter_failed = []

                        for image_path in chapter_images:

                            try:

                                self.pipeline.process_image(
                                    image_path,
                                    source_language=source_language,
                                    target_language=target_language,
                                    output_dir=chapter_output_dir
                                )

                                chapter_successful += 1
                                total_successful_images += 1

                            except Exception as error:

                                chapter_failed.append(
                                    f"{image_path} : {error}"
                                )
                                total_failed_images += 1

                                print(
                                    f"ERREUR : {image_path} : {error}",
                                    flush=True
                                )

                            processed_images += 1

                            self.batch_progress_signal.emit(
                                processed_images,
                                total_images,
                                chapter_index,
                                total_chapters
                            )

                        if chapter_failed:
                            failed_chapters.append(
                                f"Chapitre {chapter_index} : "
                                + " | ".join(chapter_failed)
                            )

                        else:
                            successful_chapters += 1
                            total_successful_images += 1

                    details = "\n".join(failed_chapters)
                    if not details:
                        details = "Aucune erreur."
                    print(
                        f"\nLots terminés : {successful_chapters} chapitres réussis, "
                        f"{len(failed_chapters)} chapitres avec erreurs.",
                        flush=True
                    )
                    self.batch_finished_signal.emit(
                    successful_chapters,
                    len(failed_chapters),
                    total_successful_images,
                    total_failed_images,
                        details
                    )

            except Exception as error:
                self.error_signal.emit(str(error))