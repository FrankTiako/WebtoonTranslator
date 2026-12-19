import shutil
import threading
from pathlib import Path
from queue import Queue

from PySide6.QtCore import QThread, Signal

from core.pipeline import TranslationPipeline, TranslationCancelled
from documents.exporter import export_document
from documents.pdf_extractor import extract_document_pages


# Codes de langue utilisés dans les métadonnées du CBZ (ComicInfo.xml)
LANGUAGE_CODES = {
    "English": "en",
    "French": "fr",
    "German": "de",
    "Japanese": "ja",
    "Korean": "ko",
    "Chinese": "zh",
    "Spanish": "es",
    "Italian": "it"
}


class TranslationWorker(QThread):

    finished_signal = Signal(str)
    error_signal = Signal(str)
    ready_signal = Signal()
    progress_signal = Signal(int, int, str)
    chapter_finished_signal = Signal(str)
    chapter_report_signal = Signal(int, int, str)
    batch_finished_signal = Signal(int, int, int, int, str)
    batch_progress_signal = Signal(int, int, int, int)
    status_signal = Signal(str)
    document_finished_signal = Signal(str, str)
    cancelled_signal = Signal(str)
    task_started_signal = Signal()
    task_ended_signal = Signal()

    def __init__(self, font_path=None, font_size=20, font_size_mode="automatic"):
        super().__init__()

        self.font_path = font_path
        self.font_size = font_size
        self.font_size_mode = font_size_mode
        self.pipeline = None
        self.tasks = Queue()

        # Arrêt demandé par l'utilisateur
        self.cancel_event = threading.Event()
        self.completed_images = 0
        self.cancel_note = ""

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

    def submit_document(
        self,
        document_path,
        source_language,
        target_language,
        output_dir,
        output_format
    ):

        self.tasks.put((
            "document",
            {"source": document_path, "format": output_format},
            source_language,
            target_language,
            output_dir
        ))

    def cancel(self):
        """Demande l'arrêt de la traduction en cours."""

        self.cancel_event.set()

    def _check_cancel(self):

        if self.cancel_event.is_set():
            raise TranslationCancelled(
                "Traduction arrêtée par l'utilisateur."
            )

    def stop(self):

        self.cancel()
        self.tasks.put(None)
        self.wait()

    def _run_document(
        self,
        options,
        source_language,
        target_language,
        output_dir
    ):
        """PDF/CBZ -> pages -> traduction -> images, CBZ ou PDF."""

        source = Path(options["source"])
        output_format = options.get("format", "images")
        output_dir = Path(output_dir)
        name = source.stem

        work_root = output_dir / "_work"
        work_dir = work_root / name
        pages_dir = work_dir / "pages"

        if output_format == "images":
            translated_dir = output_dir / name
        else:
            translated_dir = work_dir / "translated"

        try:

            # 1. Décomposition en images
            self.status_signal.emit("Extraction des pages...")

            if output_format != "images":
                self.cancel_note = (
                    f"Le fichier {output_format.upper()} n'a pas été "
                    "créé, car le document est incomplet."
                )

            def on_extract(current, total):
                self._check_cancel()
                self.status_signal.emit(
                    f"Extraction : {current}/{total}"
                )

            pages = extract_document_pages(
                source,
                pages_dir,
                progress_callback=on_extract
            )

            # 2. Traduction page par page
            translated_dir.mkdir(parents=True, exist_ok=True)

            total = len(pages)
            final_images = []
            successful = 0
            failed = []
            last_result = ""

            for index, page in enumerate(pages, start=1):

                self._check_cancel()

                try:

                    result = self.pipeline.process_image(
                        page,
                        source_language=source_language,
                        target_language=target_language,
                        output_dir=translated_dir
                    )

                    final_images.append(Path(result))
                    successful += 1
                    if output_format == "images":
                        self.completed_images += 1
                    last_result = str(result)

                except TranslationCancelled:
                    raise

                except Exception as error:

                    # La page d'origine est conservée pour que le
                    # document final reste complet
                    kept_page = translated_dir / page.name
                    shutil.copy2(page, kept_page)
                    final_images.append(kept_page)

                    failed.append(f"- {page.name} : {error}")

                    print(f"ERREUR sur {page} : {error}", flush=True)

                self.progress_signal.emit(index, total, last_result)

            # 3. Réassemblage
            if output_format == "images":
                exported = translated_dir

            else:
                self.status_signal.emit("Création du fichier...")

                exported = export_document(
                    final_images,
                    output_dir / name,
                    output_format,
                    title=name,
                    language=LANGUAGE_CODES.get(target_language)
                )

            details = "\n".join(failed) if failed else "Aucune erreur."

            self.chapter_report_signal.emit(
                successful,
                len(failed),
                details
            )

            self.document_finished_signal.emit(
                str(exported),
                last_result
            )

        finally:

            # Suppression des fichiers de travail
            shutil.rmtree(work_dir, ignore_errors=True)

            try:
                work_root.rmdir()
            except OSError:
                pass

    def run(self):

        try:
            print("Initialisation du worker...", flush=True)

            self.pipeline = TranslationPipeline(
                font_path=self.font_path,
                font_size=self.font_size,
                font_size_mode=self.font_size_mode
            )

            self.pipeline.cancel_check = self.cancel_event.is_set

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

            is_job = task_type in {"single", "chapter", "batch", "document"}

            if is_job:
                self.cancel_event.clear()
                self.completed_images = 0
                self.cancel_note = ""
                self.task_started_signal.emit()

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

                    self.completed_images += 1
                    self.finished_signal.emit(str(result))

                elif task_type == "chapter":

                    total = len(data)
                    last_result = ""

                    successful = 0
                    failed = []

                    for index, image_path in enumerate(data, start=1):

                        self._check_cancel()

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
                            self.completed_images += 1
                            last_result = str(result)

                        except TranslationCancelled:
                            raise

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

                elif task_type == "document":

                    self._run_document(
                        data,
                        source_language,
                        target_language,
                        output_dir
                    )

                elif task_type == "batch":

                    total_chapters = len(data)
                    successful_chapters = 0
                    failed_chapters = []
                    total_images = sum(len(chapter) for chapter in data)
                    processed_images = 0

                    total_successful_images = 0
                    total_failed_images = 0

                    for chapter_index, chapter_images in enumerate(data, start=1):

                        self._check_cancel()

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

                            self._check_cancel()

                            try:

                                self.pipeline.process_image(
                                    image_path,
                                    source_language=source_language,
                                    target_language=target_language,
                                    output_dir=chapter_output_dir
                                )

                                chapter_successful += 1
                                total_successful_images += 1
                                self.completed_images += 1

                            except TranslationCancelled:
                                raise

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

            except TranslationCancelled:

                message = "Traduction arrêtée."

                if self.completed_images:
                    message += (
                        f"\n\n{self.completed_images} image(s) déjà "
                        "traduite(s) conservée(s) dans le dossier "
                        "de destination."
                    )

                if self.cancel_note:
                    message += f"\n\n{self.cancel_note}"

                self.cancelled_signal.emit(message)

            except Exception as error:
                self.error_signal.emit(str(error))

            finally:
                if is_job:
                    self.task_ended_signal.emit()