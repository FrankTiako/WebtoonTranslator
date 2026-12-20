import json
import shutil
import threading
from pathlib import Path
from queue import Queue

from PySide6.QtCore import QThread, Signal

from core.chapter_job import ChapterJob
from core.pipeline import TranslationPipeline, TranslationCancelled
from documents.exporter import export_document
from documents.pdf_extractor import extract_document_pages
from documents.quality import DEFAULT_QUALITY, get_quality


# Dossier (caché) où est gardé l'état de reprise d'un chapitre
RESUME_DIRNAME = ".webtoon_resume"

RESUME_HINT = (
    "La progression est conservée : relancez la même traduction "
    "(mêmes images, mêmes langues) pour reprendre là où elle s'est arrêtée."
)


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
    # docs réussis, docs échoués, pages réussies, pages échouées,
    # détails, chemin du résultat, dernière image
    documents_finished_signal = Signal(int, int, int, int, str, str, str)
    # document courant, nb de documents, page, nb de pages, dernière image
    document_progress_signal = Signal(int, int, int, int, str)
    cancelled_signal = Signal(str)
    task_started_signal = Signal()
    task_ended_signal = Signal()
    # nombre de pages pouvant être relancées (0 = rien à relancer)
    failures_signal = Signal(int)
    # pages, total, dernière image
    retry_progress_signal = Signal(int, int, str)
    # pages corrigées, pages encore en échec, détails, dernière image
    retry_finished_signal = Signal(int, int, str, str)
    # nombre de traductions gardées dans le cache local
    cache_info_signal = Signal(int)

    def __init__(
        self,
        font_path=None,
        font_size=20,
        font_size_mode="automatic",
        quality=DEFAULT_QUALITY,
        cache_enabled=True
    ):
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

        # True pendant un travail dont l'état de reprise est conservé
        self.resume_possible = False

        # Préréglage de qualité (vitesse / netteté) et cache de traduction
        self.quality = get_quality(quality)
        self.cache_enabled = cache_enabled

        # Pages en échec du dernier travail, relançables une par une :
        # liste d'entrées {"kind": "chapter" | "document", "pages": [...], ...}
        self.retry_plan = []

    def update_font(self, font_path):
        self.tasks.put(("font", font_path, None, None, None))

    def update_font_size(self, font_size):
        self.tasks.put(("font_size", font_size, None, None, None))

    def update_font_size_mode(self, mode):
        self.tasks.put(("font_size_mode", mode, None, None, None))

    def update_quality(self, name):
        self.tasks.put(("quality", name, None, None, None))

    def set_cache_enabled(self, enabled):
        self.tasks.put(("cache_enabled", bool(enabled), None, None, None))

    def clear_cache(self):
        self.tasks.put(("cache_clear", None, None, None, None))

    def submit_retry(self, source_language, target_language):
        """Relance uniquement les pages en échec du dernier travail."""

        self.tasks.put((
            "retry",
            None,
            source_language,
            target_language,
            None
        ))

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

    def submit_documents(
        self,
        document_paths,
        source_language,
        target_language,
        output_dir,
        output_format
    ):
        """Met en file une suite de PDF / CBZ, traités l'un après l'autre."""

        self.tasks.put((
            "documents",
            {"sources": list(document_paths), "format": output_format},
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

        self.submit_documents(
            [document_path],
            source_language,
            target_language,
            output_dir,
            output_format
        )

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

    def _update_cancel_note(self, finished_documents, output_format):
        """Message affiché si l'utilisateur arrête la traduction."""

        parts = []

        if finished_documents:
            parts.append(
                f"{finished_documents} document(s) entièrement traité(s) "
                "et conservé(s)."
            )

        if output_format != "images":
            parts.append(
                f"Le fichier {output_format.upper()} du document en cours "
                "n'a pas été créé, car il est incomplet."
            )

        self.cancel_note = " ".join(parts)

    # ------------------------------------------------------------------
    # Pages en échec : relance ciblée
    # ------------------------------------------------------------------
    def _set_retry_plan(self, plan):

        self.retry_plan = [entry for entry in plan if entry["pages"]]

        self.failures_signal.emit(
            sum(len(entry["pages"]) for entry in self.retry_plan)
        )

    def _emit_cache_info(self):

        cache = getattr(self.pipeline, "translation_cache", None)

        if cache is not None:
            self.cache_info_signal.emit(len(cache))

    def _run_retry(self, source_language, target_language):
        """Retraite seulement les pages en échec, dans les mêmes dossiers.

        Les pages déjà réussies ne sont ni relues par l'OCR ni redessinées.
        Pour un PDF / CBZ, le fichier final est recréé à la fin.
        """

        plan = list(self.retry_plan)

        if not plan:
            raise ValueError("Aucune page en échec à relancer.")

        total = sum(len(entry["pages"]) for entry in plan)
        done_before = 0
        fixed = 0
        still_failed = 0
        details = []
        new_plan = []
        last_image = ""

        for entry in plan:

            self._check_cancel()

            pages = entry["pages"]
            count = len(pages)
            is_document = entry["kind"] == "document"

            def on_progress(equivalent, last, offset=done_before):
                self.retry_progress_signal.emit(
                    offset + equivalent,
                    total,
                    last
                )

            if is_document:
                label = f"{entry['name']} — "
                state_dir = entry["work_dir"] / "state_retry"
            else:
                label = ""
                state_dir = entry["output_dir"] / RESUME_DIRNAME

            self.resume_possible = True

            job = ChapterJob(
                self.pipeline,
                pages,
                entry["output_dir"],
                source_language,
                target_language,
                state_dir=state_dir,
                progress_callback=self._job_callback(
                    source_language,
                    count,
                    on_progress,
                    label
                )
            )

            result = job.run()

            self.resume_possible = False

            remaining = result["failed_pages"]

            fixed += count - len(remaining)
            still_failed += len(remaining)
            self.completed_images += count - len(remaining)

            if result["last_result"]:
                last_image = result["last_result"]

            for line in result["failed"]:
                details.append(f"{label}{line}")

            if is_document:

                # Le fichier final est recréé avec les pages corrigées
                if entry["output_format"] != "images":

                    self.status_signal.emit(f"{label}Création du fichier...")

                    final_images = [
                        entry["output_dir"] / f"{page.stem}.png"
                        for page in entry["all_pages"]
                    ]

                    export_document(
                        final_images,
                        entry["output_base"],
                        entry["output_format"],
                        title=entry["title"],
                        language=entry["language"],
                        dpi=self.quality["pdf_dpi"],
                        jpeg_quality=self.quality["jpeg_quality"]
                    )

                if not remaining:
                    self._remove_work_dir(entry["work_dir"])

            if remaining:
                updated = dict(entry)
                updated["pages"] = remaining
                new_plan.append(updated)

            done_before += count

        self._set_retry_plan(new_plan)
        self._emit_cache_info()

        self.retry_finished_signal.emit(
            fixed,
            still_failed,
            "\n".join(details) if details else "Aucune erreur.",
            last_image
        )

    @staticmethod
    def _remove_work_dir(work_dir):
        """Supprime le dossier de travail d'un document (et _work s'il est
        vide)."""

        work_dir = Path(work_dir)

        shutil.rmtree(work_dir, ignore_errors=True)

        try:
            work_dir.parent.rmdir()
        except OSError:
            pass

    # ------------------------------------------------------------------
    # Outils communs aux modes chapitre / lots / documents
    # ------------------------------------------------------------------
    def _job_callback(self, source_language, page_count, on_progress, label=""):
        """Adapte la progression de ChapterJob aux signaux de l'interface.

        on_progress(pages_équivalentes, dernière_image) émet le signal
        propre au mode. Le statut (OCR, traduction...) est émis ensuite
        pour rester visible sur le bouton.
        """

        def callback(done, total_units, phase, current, count, last):

            if phase == "load_ocr":
                self.status_signal.emit(
                    f"{label}Chargement de l'OCR ({source_language})..."
                )
                return

            equivalent = 0

            if total_units:
                equivalent = min(
                    page_count,
                    int(done / total_units * page_count)
                )

            on_progress(equivalent, last)

            if phase == "ocr":
                self.status_signal.emit(f"{label}OCR : {current}/{count}")

            elif phase == "translate" and current < count:

                if count > 1:
                    self.status_signal.emit(
                        f"{label}Traduction : requête {current + 1}/{count}"
                    )
                else:
                    self.status_signal.emit(
                        f"{label}Traduction du chapitre..."
                    )

        return callback

    def _extract_pages(self, source, pages_dir, prefix):
        """Décompose un PDF / CBZ en images, ou réutilise une extraction
        déjà complète (cas d'une reprise)."""

        source = Path(source)
        pages_dir = Path(pages_dir)

        marker = pages_dir / ".extracted.json"

        stat = source.stat()
        signature = {
            "size": stat.st_size,
            "mtime": int(stat.st_mtime),
            "width": self.quality["pdf_width"]
        }

        if marker.exists():

            try:
                data = json.loads(marker.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = None

            if data and data.get("signature") == signature:

                pages = [pages_dir / name for name in data.get("pages", [])]

                if pages and all(page.exists() for page in pages):

                    self.status_signal.emit(
                        f"{prefix}Pages déjà extraites, reprise..."
                    )

                    return pages

        shutil.rmtree(pages_dir, ignore_errors=True)

        self.status_signal.emit(f"{prefix}Extraction des pages...")

        def on_extract(current, total):
            self._check_cancel()
            self.status_signal.emit(f"{prefix}Extraction : {current}/{total}")

        pages = extract_document_pages(
            source,
            pages_dir,
            target_width=self.quality["pdf_width"],
            progress_callback=on_extract,
            png_level=self.quality["png_level"]
        )

        marker.write_text(
            json.dumps({
                "signature": signature,
                "pages": [Path(page).name for page in pages]
            }),
            encoding="utf-8"
        )

        return [Path(page) for page in pages]

    def _process_document(
        self,
        source,
        name,
        output_format,
        source_language,
        target_language,
        output_dir,
        document_index,
        document_count
    ):
        """PDF/CBZ -> pages -> traduction du chapitre -> images, CBZ ou PDF.

        Traite UN document et retourne un dictionnaire de résultats.
        Si le travail est interrompu (arrêt, erreur), les pages extraites
        et l'état de reprise restent dans <sortie>/_work/<nom> : relancer
        la même traduction reprend où elle s'est arrêtée. Ce dossier n'est
        supprimé qu'une fois le document terminé SANS page en échec : sinon
        il est gardé pour pouvoir relancer uniquement ces pages.
        """

        source = Path(source)
        output_dir = Path(output_dir)

        prefix = ""
        if document_count > 1:
            prefix = f"Document {document_index}/{document_count} — "

        work_root = output_dir / "_work"
        work_dir = work_root / name
        pages_dir = work_dir / "pages"
        state_dir = work_dir / "state"

        if output_format == "images":
            translated_dir = output_dir / name
        else:
            translated_dir = work_dir / "translated"

        finished = False

        try:

            # 1. Décomposition en images (ou réutilisation)
            pages = self._extract_pages(source, pages_dir, prefix)

            translated_dir.mkdir(parents=True, exist_ok=True)

            total = len(pages)

            def on_progress(equivalent, last):
                self.document_progress_signal.emit(
                    document_index,
                    document_count,
                    equivalent,
                    total,
                    last
                )

            # 2. OCR, traduction du chapitre entier, rendu
            self.resume_possible = True

            job = ChapterJob(
                self.pipeline,
                pages,
                translated_dir,
                source_language,
                target_language,
                state_dir=state_dir,
                progress_callback=self._job_callback(
                    source_language,
                    total,
                    on_progress,
                    prefix
                )
            )

            result = job.run()

            final_images = result["images"]
            failed_pages = result["failed_pages"]
            failed = [
                f"- {source.name} / {line[2:]}"
                for line in result["failed"]
            ]
            successful = total - len(failed)
            last_result = result["last_result"]

            if output_format == "images":
                self.completed_images += successful

            # 3. Réassemblage
            if output_format == "images":
                exported = translated_dir

            else:
                self.status_signal.emit(f"{prefix}Création du fichier...")

                exported = export_document(
                    final_images,
                    output_dir / name,
                    output_format,
                    title=source.stem,
                    language=LANGUAGE_CODES.get(target_language),
                    dpi=self.quality["pdf_dpi"],
                    jpeg_quality=self.quality["jpeg_quality"]
                )

            self.resume_possible = False

            retry = None

            if failed_pages:

                # Les pages extraites et les pages déjà rendues sont gardées
                # pour relancer seulement les pages en échec
                retry = {
                    "kind": "document",
                    "name": name,
                    "pages": list(failed_pages),
                    "all_pages": list(pages),
                    "output_dir": translated_dir,
                    "output_base": output_dir / name,
                    "output_format": output_format,
                    "work_dir": work_dir,
                    "title": source.stem,
                    "language": LANGUAGE_CODES.get(target_language)
                }

            else:
                finished = True

            return {
                "exported": str(exported),
                "last_result": last_result,
                "successful": successful,
                "failed": failed,
                "retry": retry
            }

        finally:

            # Les fichiers de travail ne sont supprimés qu'en cas de
            # réussite : sinon ils servent à la reprise
            if finished:

                shutil.rmtree(work_dir, ignore_errors=True)

                try:
                    work_root.rmdir()
                except OSError:
                    pass

    def _run_documents(
        self,
        options,
        source_language,
        target_language,
        output_dir
    ):
        """Traite une suite de PDF / CBZ, l'un après l'autre.

        Un document en erreur n'arrête pas les suivants.
        """

        sources = [Path(path) for path in options["sources"]]
        output_format = options.get("format", "images")
        output_dir = Path(output_dir)

        document_count = len(sources)

        used_names = set()

        documents_ok = 0
        documents_failed = 0
        pages_ok = 0
        pages_failed = 0
        details = []
        results = []
        last_image = ""
        retry_plan = []

        for document_index, source in enumerate(sources, start=1):

            self._check_cancel()
            self._update_cancel_note(documents_ok, output_format)

            # Deux fichiers de même nom dans des dossiers différents
            # ne doivent pas s'écraser
            name = source.stem
            counter = 2

            while name.lower() in used_names:
                name = f"{source.stem}_{counter}"
                counter += 1

            used_names.add(name.lower())

            try:

                result = self._process_document(
                    source,
                    name,
                    output_format,
                    source_language,
                    target_language,
                    output_dir,
                    document_index,
                    document_count
                )

            except TranslationCancelled:
                raise

            except Exception as error:

                documents_failed += 1
                details.append(
                    f"- {source.name} : {error} "
                    "(progression conservée, relancez pour reprendre)"
                )

                print(f"ERREUR sur le document {source} : {error}", flush=True)

                continue

            documents_ok += 1
            pages_ok += result["successful"]
            pages_failed += len(result["failed"])
            details.extend(result["failed"])
            results.append(result["exported"])

            if result["retry"]:
                retry_plan.append(result["retry"])

            if result["last_result"]:
                last_image = result["last_result"]

        if document_count == 1 and results:
            result_path = results[0]
        else:
            result_path = str(output_dir)

        self._set_retry_plan(retry_plan)
        self._emit_cache_info()

        self.documents_finished_signal.emit(
            documents_ok,
            documents_failed,
            pages_ok,
            pages_failed,
            "\n".join(details) if details else "Aucune erreur.",
            result_path,
            last_image
        )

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

            is_job = task_type in {
                "single", "chapter", "batch", "documents", "retry"
            }

            if is_job:
                self.cancel_event.clear()
                self.completed_images = 0
                self.cancel_note = ""
                self.resume_possible = False
                self.task_started_signal.emit()

                # Un nouveau travail remplace la liste des pages à relancer
                if task_type != "retry":
                    self.retry_plan = []
                    self.failures_signal.emit(0)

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

                elif task_type == "quality":
                    self.quality = get_quality(data)

                elif task_type == "cache_enabled":
                    self.cache_enabled = data
                    self.pipeline.translation_cache.enabled = data

                elif task_type == "cache_clear":
                    self.pipeline.translation_cache.clear()
                    self._emit_cache_info()

                elif task_type == "retry":
                    self._run_retry(source_language, target_language)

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

                    def on_chapter_progress(equivalent, last):
                        self.progress_signal.emit(equivalent, total, last)

                    self.resume_possible = True

                    job = ChapterJob(
                        self.pipeline,
                        data,
                        output_dir,
                        source_language,
                        target_language,
                        state_dir=Path(output_dir) / RESUME_DIRNAME,
                        progress_callback=self._job_callback(
                            source_language,
                            total,
                            on_chapter_progress
                        )
                    )

                    result = job.run()

                    self.resume_possible = False

                    self._set_retry_plan([{
                        "kind": "chapter",
                        "pages": list(result["failed_pages"]),
                        "output_dir": Path(output_dir)
                    }])
                    self._emit_cache_info()

                    failed = result["failed"]
                    successful = total - len(failed)

                    self.completed_images += successful

                    self.chapter_report_signal.emit(
                        successful,
                        len(failed),
                        "\n".join(failed) if failed else "Aucune erreur."
                    )

                    self.chapter_finished_signal.emit(result["last_result"])

                elif task_type == "documents":

                    self._run_documents(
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
                    batch_retry_plan = []

                    for chapter_index, chapter_images in enumerate(data, start=1):

                        self._check_cancel()

                        chapter_name = Path(chapter_images[0]).parent.name

                        chapter_output_dir = Path(output_dir) / chapter_name
                        chapter_output_dir.mkdir(parents=True, exist_ok=True)

                        print(
                            f"\nTraitement du chapitre {chapter_index}/{total_chapters}",
                            flush=True
                        )

                        chapter_total = len(chapter_images)
                        already_processed = processed_images

                        def on_batch_progress(
                            equivalent,
                            last,
                            offset=already_processed,
                            chapter_number=chapter_index
                        ):
                            self.batch_progress_signal.emit(
                                offset + equivalent,
                                total_images,
                                chapter_number,
                                total_chapters
                            )

                        label = f"Chapitre {chapter_index}/{total_chapters} — "

                        try:

                            self.resume_possible = True

                            job = ChapterJob(
                                self.pipeline,
                                chapter_images,
                                chapter_output_dir,
                                source_language,
                                target_language,
                                state_dir=chapter_output_dir / RESUME_DIRNAME,
                                progress_callback=self._job_callback(
                                    source_language,
                                    chapter_total,
                                    on_batch_progress,
                                    label
                                )
                            )

                            result = job.run()

                            self.resume_possible = False

                        except TranslationCancelled:
                            raise

                        except Exception as error:

                            # Un chapitre en erreur n'arrête pas les suivants
                            total_failed_images += chapter_total
                            failed_chapters.append(
                                f"Chapitre {chapter_index} : {error} "
                                "(progression conservée, relancez pour "
                                "reprendre)"
                            )

                            print(
                                f"ERREUR sur le chapitre {chapter_index} : "
                                f"{error}",
                                flush=True
                            )

                            processed_images += chapter_total

                            continue

                        chapter_failed = result["failed"]
                        chapter_successful = chapter_total - len(chapter_failed)

                        batch_retry_plan.append({
                            "kind": "chapter",
                            "pages": list(result["failed_pages"]),
                            "output_dir": chapter_output_dir
                        })

                        total_successful_images += chapter_successful
                        total_failed_images += len(chapter_failed)
                        self.completed_images += chapter_successful

                        processed_images += chapter_total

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

                    self._set_retry_plan(batch_retry_plan)
                    self._emit_cache_info()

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

                if self.resume_possible:
                    message += f"\n\n{RESUME_HINT}"

                self.resume_possible = False

                self.cancelled_signal.emit(message)

            except Exception as error:

                message = str(error)

                if self.resume_possible:
                    message += f"\n\n{RESUME_HINT}"

                self.resume_possible = False

                self.error_signal.emit(message)

            finally:
                if is_job:
                    self.task_ended_signal.emit()

class ProviderTestWorker(QThread):
    """Teste une configuration de fournisseur IA sans bloquer l'interface."""

    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, manager, config, parent=None):
        super().__init__(parent)

        self.manager = manager
        self.config = config

    def run(self):

        try:
            answer = self.manager.test_config(self.config)
            self.succeeded.emit(answer)

        except Exception as error:
            self.failed.emit(f"{type(error).__name__} : {error}")
