"""Fenêtre principale : assemble les panneaux et les relie au worker."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QMainWindow, QMessageBox, QStackedWidget,
    QVBoxLayout, QWidget
)

from core import edit_project
from documents.listing import list_chapters, list_images
from documents.quality import get_quality
from gui.editor_dialog import BubbleEditorDialog
from gui.panels.action_panel import ActionPanel
from gui.panels.input_panel import InputPanel
from gui.panels.output_panel import OutputPanel
from gui.panels.preview_panel import PreviewPanel
from gui.panels.settings_panel import SettingsPanel
from gui.panels.sidebar import Sidebar
from gui.styles import THEMES, DEFAULT_THEME, build_stylesheet
from gui.widgets import make_label, scrollable
from gui.workers import TranslationWorker


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Webtoon Translator")
        self.resize(1380, 860)
        self.setMinimumSize(1100, 680)

        self.settings = QSettings("WebtoonTranslator", "WebtoonTranslator")
        self.chapter_report = {"successful": 0, "failed": 0, "details": ""}

        # Pages en échec relançables, et langues du dernier travail
        self.failure_count = 0
        self.last_languages = None

        self.create_interface()
        self.create_worker()
        self.connect_panels()
        self.apply_theme(
            self.settings.value("theme", DEFAULT_THEME), save=False
        )

        self.actions_panel.set_busy("Initialisation des modèles...")
        self.worker.start()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def create_interface(self):

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = Sidebar(self.settings)
        self.input_panel = InputPanel()
        self.output_panel = OutputPanel(self.settings)
        self.actions_panel = ActionPanel()
        self.preview_panel = PreviewPanel(self.settings)
        self.settings_panel = SettingsPanel(self.settings)

        self.pages = QStackedWidget()
        self.pages.addWidget(scrollable(self.create_dashboard()))
        self.pages.addWidget(scrollable(self.settings_panel))

        main_layout.addWidget(self.sidebar)
        main_layout.addWidget(self.pages)

    def create_dashboard(self):

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(36, 30, 36, 30)
        root.setSpacing(22)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(make_label("TABLEAU DE BORD", "SectionTitle"))
        titles.addWidget(make_label(
            "Traduisez vos Webtoons grâce à l'intelligence artificielle.",
            "Muted"
        ))
        header.addLayout(titles, 1)

        chip = make_label("⚡  1 requête IA par chapitre", "Chip")
        chip.setWordWrap(False)
        chip.setToolTip(
            "Tout le texte d'un chapitre part en une seule requête (plusieurs "
            "seulement s'il dépasse le budget de jetons)."
        )
        header.addWidget(chip, alignment=Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(22)

        left_widget = QWidget()
        left_widget.setFixedWidth(410)
        left = QVBoxLayout(left_widget)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(16)

        for panel in (self.input_panel, self.output_panel, self.actions_panel):
            left.addWidget(panel)

        left.addStretch()
        body.addWidget(left_widget, alignment=Qt.AlignmentFlag.AlignTop)
        body.addWidget(self.preview_panel, 1)
        root.addLayout(body, 1)

        return content

    def create_worker(self):

        settings, output = self.settings_panel, self.output_panel

        self.worker = TranslationWorker(
            font_path=settings.font_path,
            font_size=settings.font_size,
            font_size_mode=settings.font_size_mode,
            quality=settings.quality,
            cache_enabled=settings.cache_enabled,
            image_format=output.image_format,
            image_quality=output.image_quality,
            keep_edit=output.keep_edit
        )

        worker, actions = self.worker, self.actions_panel

        for signal, slot in (
            (worker.finished_signal, self.on_translation_finished),
            (worker.error_signal, self.on_translation_error),
            (worker.ready_signal, actions.set_idle),
            (worker.progress_signal, self.on_chapter_progress),
            (worker.chapter_finished_signal, self.on_chapter_finished),
            (worker.chapter_report_signal, self.on_chapter_report),
            (worker.batch_progress_signal, self.on_batch_progress),
            (worker.batch_finished_signal, self.on_batch_finished),
            (worker.status_signal, actions.set_status),
            (worker.documents_finished_signal, self.on_documents_finished),
            (worker.document_progress_signal, self.on_document_progress),
            (worker.cancelled_signal, self.on_cancelled),
            (worker.task_started_signal, actions.task_started),
            (worker.task_ended_signal, actions.task_ended),
            (worker.failures_signal, self.on_failures_changed),
            (worker.retry_progress_signal, self.on_retry_progress),
            (worker.retry_finished_signal, self.on_retry_finished),
            (worker.cache_info_signal, settings.show_cache_count),
            (worker.eta_signal, actions.set_eta),
            (worker.preview_finished_signal, self.on_preview_finished),
            (worker.project_ready_signal, self.on_project_ready),
        ):
            signal.connect(slot)

    def connect_panels(self):

        settings, worker = self.settings_panel, self.worker

        self.sidebar.page_requested.connect(self.pages.setCurrentIndex)
        self.sidebar.collapsed_changed.connect(self.preview_panel.timer.start)
        self.input_panel.image_selected.connect(
            self.preview_panel.show_original
        )
        self.output_panel.options_changed.connect(self.on_output_options)

        settings.theme_selected.connect(self.apply_theme)
        settings.font_changed.connect(worker.update_font)
        settings.font_size_changed.connect(worker.update_font_size)
        settings.font_mode_changed.connect(worker.update_font_size_mode)
        settings.quality_changed.connect(worker.update_quality)
        settings.cache_changed.connect(worker.set_cache_enabled)
        settings.cache_clear_requested.connect(worker.clear_cache)

        self.actions_panel.translate_clicked.connect(self.start_translation)
        self.actions_panel.preview_clicked.connect(self.start_preview)
        self.actions_panel.retry_clicked.connect(self.start_retry)
        self.actions_panel.stop_clicked.connect(worker.cancel)
        self.actions_panel.edit_clicked.connect(self.open_editor)

    def apply_theme(self, name, save=True):

        if name not in THEMES:
            name = DEFAULT_THEME

        self.setStyleSheet(build_stylesheet(name))
        self.settings_panel.show_theme(name)

        if save:
            self.settings.setValue("theme", name)

    def on_output_options(self):

        output = self.output_panel
        self.worker.update_output_options(
            output.image_format, output.image_quality, output.keep_edit
        )

    def closeEvent(self, event):

        if self.worker.isRunning():
            self.worker.stop()

        event.accept()

    # ------------------------------------------------------------------
    # Lancement
    # ------------------------------------------------------------------
    def checked_languages(self):
        """Les deux langues, ou None (avec un message) si identiques."""
        source, target = self.input_panel.languages()

        if source == target:
            QMessageBox.warning(
                self, "Langues identiques",
                "Veuillez sélectionner deux langues différentes."
            )
            return None

        if not self.input_panel.kind:
            QMessageBox.warning(
                self, "Fichier manquant",
                "Veuillez importer une image ou un chapitre."
            )
            return None

        return source, target

    def start_preview(self):

        languages = self.checked_languages()

        if not languages:
            return

        self.actions_panel.set_busy("Aperçu en cours...")
        self.worker.submit_preview(
            self.input_panel.kind,
            self.input_panel.paths[0],
            self.actions_panel.page_box.value(),
            *languages
        )

    def on_preview_finished(self, original, translated):

        self.actions_panel.set_idle()
        self.preview_panel.show_pair(original, translated)

    def start_translation(self):

        languages = self.checked_languages()

        if not languages:
            return

        output = self.output_panel.output_path

        if not output:
            QMessageBox.warning(
                self, "Destination manquante",
                "Veuillez choisir un dossier de destination."
            )
            return

        kind, paths = self.input_panel.kind, self.input_panel.paths
        actions = self.actions_panel
        self.chapter_report = {"successful": 0, "failed": 0, "details": ""}
        self.last_languages = languages

        if kind == "document":
            actions.set_busy("Préparation des documents...")
            # Chaque document vaut 1000 points, répartis sur ses pages
            actions.show_progress(0, len(paths) * 1000)
            self.worker.submit_documents(
                paths, *languages, output, self.output_panel.output_format
            )

        elif kind == "batch":
            chapters = list_chapters(paths[0])

            if not chapters:
                QMessageBox.warning(
                    self, "Aucun chapitre",
                    "Aucun chapitre contenant des images n'a été trouvé."
                )
                return

            actions.set_busy(f"Préparation : {len(chapters)} chapitres...")
            actions.show_progress(0, sum(len(c) for c in chapters))
            self.worker.submit_batch(chapters, *languages, output)

        elif kind == "folder":
            images = list_images(paths[0])

            if not images:
                QMessageBox.warning(
                    self, "Aucune image",
                    "Aucune image compatible trouvée dans ce dossier."
                )
                return

            actions.set_busy(f"Préparation : {len(images)} images...")
            actions.show_progress(0, len(images))
            self.worker.submit_chapter(images, *languages, output)

        else:
            actions.set_busy("Traduction en cours...")
            self.worker.submit(paths[0], *languages, output)

    # ------------------------------------------------------------------
    # Correction des bulles
    # ------------------------------------------------------------------
    def on_project_ready(self, project_dir):

        self.settings.setValue("last_project", project_dir)

    def open_editor(self):

        project = self.settings.value("last_project", "")

        if not project or not edit_project.list_pages(project):
            project = ""

        # Propose le dernier projet ; un autre dossier _edition reste possible
        chosen = QFileDialog.getExistingDirectory(
            self, "Dossier _edition à corriger", project
        )

        if not chosen:
            return

        if not edit_project.list_pages(chosen):
            QMessageBox.warning(
                self, "Rien à corriger",
                "Choisissez un dossier _edition (ou, pour un PDF / CBZ, le "
                "sous-dossier au nom du document) contenant « bubbles »."
            )
            return

        settings = self.settings_panel
        quality = get_quality(settings.quality)

        BubbleEditorDialog(
            chosen, settings.font_path, settings.font_size,
            settings.font_size_mode, self.output_panel.image_quality,
            dpi=quality["pdf_dpi"], jpeg_quality=quality["jpeg_quality"],
            parent=self
        ).exec()

    # ------------------------------------------------------------------
    # Suivi du travail
    # ------------------------------------------------------------------
    def on_failures_changed(self, count):

        self.failure_count = count
        self.actions_panel.set_failures(count)

    def start_retry(self):

        if not self.last_languages or self.failure_count == 0:
            return

        self.actions_panel.set_busy("Relance des pages en échec...")
        self.actions_panel.show_progress(0, self.failure_count)
        self.worker.submit_retry(*self.last_languages)

    def on_retry_progress(self, current, total, image_path):

        self.actions_panel.progress_bar.setMaximum(total)
        self.actions_panel.progress_bar.setValue(current)

        self.actions_panel.set_status(f"Relance : {current}/{total}")

        if image_path:
            self.preview_panel.show_translated(image_path)



    def on_retry_finished(self, fixed, still_failed, details, last_image):

        self.actions_panel.set_idle()

        message = (
            "Relance terminée !\n\n"
            f"Pages corrigées : {fixed}\n"
            f"Pages toujours en échec : {still_failed}"
        )

        if still_failed > 0:
            message += f"\n\nDétails des erreurs :\n{details}"

        QMessageBox.information(self, "Bilan de la relance", message)

        if last_image and Path(last_image).exists():
            self.preview_panel.show_translated(last_image)

    def on_translation_finished(self, image_path):

        self.preview_panel.show_translated(image_path)

        self.actions_panel.set_idle()

        QMessageBox.information(
            self,
            "Traduction terminée",
            "Votre image a été traduite avec succès !"
        )



    def on_chapter_report(self, successful, failed, details):

        self.chapter_report = {
            "successful": successful,
            "failed": failed,
            "details": details
        }



    def on_batch_progress(
        self,
        current,
        total,
        current_chapter,
        total_chapters
    ):

        self.actions_panel.progress_bar.setMaximum(total)
        self.actions_panel.progress_bar.setValue(current)

        self.actions_panel.set_status(
            f"Chapitre {current_chapter}/{total_chapters} "
            f"— Image {current}/{total}"
        )



    def on_chapter_progress(self, current, total, image_path):

        self.actions_panel.set_status(
            f"Traduction : {current}/{total}"
        )
        self.actions_panel.progress_bar.setMaximum(total)
        self.actions_panel.progress_bar.setValue(current)

        self.preview_panel.show_translated(image_path)



    def on_chapter_finished(self, image_path):

        self.actions_panel.set_idle()

        successful = self.chapter_report["successful"]
        failed = self.chapter_report["failed"]
        details = self.chapter_report["details"]

        message = (
            f"Chapitre terminé !\n\n"
            f"Images réussies : {successful}\n"
            f"Images échouées : {failed}"
        )

        if failed > 0:
            message += f"\n\nDétails des erreurs :\n{details}"

            if self.failure_count > 0:
                message += (
                    "\n\nUtilisez « Relancer les pages en échec » pour "
                    "retraiter uniquement ces images."
                )

        QMessageBox.information(
            self,
            "Bilan de la traduction",
            message
        )

        self.preview_panel.show_translated(image_path)



    def on_batch_finished(
        self,
        successful_chapters,
        failed_chapters,
        successful_images,
        failed_images,
        details
    ):

        self.actions_panel.set_idle()

        message = (
            "Traitement par lots terminé !\n\n"
            f"Chapitres réussis : {successful_chapters}\n"
            f"Chapitres avec erreurs : {failed_chapters}\n\n"
            f"Images réussies : {successful_images}\n"
            f"Images échouées : {failed_images}"
        )

        if failed_images > 0:
            message += f"\n\nDétails des erreurs :\n{details}"

            if self.failure_count > 0:
                message += (
                    "\n\nUtilisez « Relancer les pages en échec » pour "
                    "retraiter uniquement ces images."
                )

        QMessageBox.information(
            self,
            "Bilan du traitement par lots",
            message
        )



    def on_translation_error(self, error):

        self.actions_panel.set_idle()
        QMessageBox.critical(
            self,
            "Erreur de traduction",
            f"Une erreur est survenue :\n{error}"
        )

    def on_document_progress(
        self,
        document_index,
        document_count,
        page,
        total_pages,
        image_path
    ):

        done = (document_index - 1) * 1000 + int(page / total_pages * 1000)

        self.actions_panel.progress_bar.setMaximum(document_count * 1000)
        self.actions_panel.progress_bar.setValue(done)

        if document_count > 1:
            self.actions_panel.set_status(
                f"Document {document_index}/{document_count} "
                f"— Page {page}/{total_pages}"
            )
        else:
            self.actions_panel.set_status(f"Traduction : {page}/{total_pages}")

        if image_path:
            self.preview_panel.show_translated(image_path)



    def on_documents_finished(
        self,
        documents_ok,
        documents_failed,
        pages_ok,
        pages_failed,
        details,
        result_path,
        last_image
    ):
        self.actions_panel.set_idle()

        message = "Traitement terminé !\n\n"

        if documents_ok + documents_failed > 1:
            message += (
                f"Documents réussis : {documents_ok}\n"
                f"Documents en échec : {documents_failed}\n\n"
            )

        message += (
            f"Pages traduites : {pages_ok}\n"
            f"Pages conservées en version originale : {pages_failed}\n\n"
            f"Résultat : {result_path}"
        )

        if documents_failed > 0 or pages_failed > 0:
            message += f"\n\nDétails des erreurs :\n{details}"

        if pages_failed > 0 and self.failure_count > 0:
            message += (
                "\n\nUtilisez « Relancer les pages en échec » pour "
                "retraiter uniquement ces pages : le fichier final sera "
                "recréé. (Les fichiers de travail sont gardés dans le "
                "dossier _work en attendant.)"
            )

        QMessageBox.information(self, "Bilan du traitement", message)

        if last_image and Path(last_image).exists():
            self.preview_panel.show_translated(last_image)

    def on_cancelled(self, message):
        self.actions_panel.set_idle()
        QMessageBox.information(self, "Traduction arrêtée", message)
