
from pathlib import Path
import re
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QFrame,
    QLabel,
    QPushButton,
    QComboBox,
    QFileDialog,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QProgressBar,
    QSlider,
    QButtonGroup
)

from PySide6.QtCore import Qt, QSettings
from PySide6.QtGui import QPixmap, QFontDatabase

from gui.styles import DARK_THEME
from gui.workers import TranslationWorker
from gui.providers_panel import ProvidersPanel



class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Webtoon Translator")
        self.resize(1250, 800)
        self.setMinimumSize(1000, 650)

        self.setStyleSheet(DARK_THEME)

        self.selected_image_path = None
        self.original_pixmap = None
        self.selected_chapter_path = None
        self.selected_batch_path = None
        self.selected_output_path = None
        self.selected_document_paths = []
        self.chapter_report = {
            "successful": 0,
            "failed": 0,
            "details": ""
        }

        
        # Préférences de l'application
        self.settings = QSettings("WebtoonTranslator", "WebtoonTranslator")

        self.font_path = self.settings.value("font_path", None)
        self.font_size = int(self.settings.value("font_size", 20))
        self.font_size_mode = self.settings.value(
            "font_size_mode", "automatic"
        )
        self.output_format = self.settings.value("output_format", "images")

        # Worker permanent pour les traductions
        self.worker = TranslationWorker(
            font_path=self.font_path,
            font_size=self.font_size,
            font_size_mode=self.font_size_mode
        )

        self.worker.finished_signal.connect(
            self.on_translation_finished
        )

        self.worker.error_signal.connect(
            self.on_translation_error
        )

        self.worker.ready_signal.connect(
            self.on_worker_ready
        )

        self.worker.progress_signal.connect(self.on_chapter_progress)
        self.worker.chapter_finished_signal.connect(self.on_chapter_finished)
        self.worker.chapter_report_signal.connect(self.on_chapter_report)
        self.worker.batch_progress_signal.connect(self.on_batch_progress)
        self.worker.batch_finished_signal.connect(self.on_batch_finished)
        self.worker.status_signal.connect(self.on_worker_status)
        self.worker.documents_finished_signal.connect(self.on_documents_finished)
        self.worker.document_progress_signal.connect(self.on_document_progress)
        self.worker.cancelled_signal.connect(self.on_cancelled)
        self.worker.task_started_signal.connect(self.on_task_started)
        self.worker.task_ended_signal.connect(self.on_task_ended)

        # Création de l'interface
        self.create_interface()

        self.translate_button.setEnabled(False)
        self.translate_button.setText("Initialisation des modèles...")

        # Démarrage du worker
        self.worker.start()



    def create_interface(self):

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.pages = QStackedWidget()

        self.create_sidebar(main_layout)
        main_layout.addWidget(self.pages)

        self.create_dashboard()
        self.create_settings_page()



    def create_sidebar(self, main_layout):

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(230)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(20, 30, 20, 20)
        sidebar_layout.setSpacing(15)

        title = QLabel("WEBTOON\nTRANSLATOR")
        title.setObjectName("AppTitle")

        sidebar_layout.addWidget(title)
        sidebar_layout.addSpacing(30)

        buttons = [
            "Tableau de bord",
            "Traduction",
            "Historique",
            "Paramètres"
        ]

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        # (texte, index de page ou None si pas encore disponible)
        items = [
            ("Tableau de bord", 0),
            ("Traduction", None),
            ("Historique", None),
            ("Paramètres", 1),
        ]

        for position, (name, page_index) in enumerate(items):
            button = QPushButton(name)
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)

            if page_index is not None:
                button.clicked.connect(
                    lambda checked=False, p=page_index: self.pages.setCurrentIndex(p)
                )
            else:
                button.setEnabled(False)  # désactivé tant que la page n'existe pas

            self.nav_group.addButton(button)
            sidebar_layout.addWidget(button)

            if position == 0:
                button.setChecked(True)

        sidebar_layout.addStretch()

        version = QLabel("Version 1.0.0")
        version.setStyleSheet("color: #777D8C;")

        sidebar_layout.addWidget(version)

        main_layout.addWidget(sidebar)



    def create_dashboard(self):

        content = QWidget()
        content_layout = QVBoxLayout(content)

        content_layout.setContentsMargins(40, 35, 40, 35)
        content_layout.setSpacing(25)

        heading = QLabel("Tableau de bord")
        heading.setObjectName("SectionTitle")

        description = QLabel(
            "Traduisez vos Webtoons grâce à l'intelligence artificielle."
        )

        content_layout.addWidget(heading)
        content_layout.addWidget(description)

        content_layout.addSpacing(20)

        self.create_import_section(content_layout)
        self.create_language_section(content_layout)

        self.create_preview_section(content_layout)

        content_layout.addStretch()

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        scroll_area.setWidget(content)

        self.pages.addWidget(scroll_area)



    def create_settings_page(self):

        page = QWidget()
        layout = QVBoxLayout(page)

        layout.setContentsMargins(40, 35, 40, 35)
        layout.setSpacing(20)

        heading = QLabel("Paramètres")
        heading.setObjectName("SectionTitle")

        description = QLabel(
            "Personnalisez l'apparence de vos traductions."
        )

        font_title = QLabel("Police de traduction")

        self.font_label = QLabel(
            "Police actuelle : Par défaut"
        )

        if self.font_path:
            self.font_label.setText(
                f"Police actuelle : {Path(self.font_path).name}"
            )

        self.font_button = QPushButton("Choisir une police")
        mode_title = QLabel("Mode de dimensionnement")

        self.font_size_mode_combo = QComboBox()
        self.font_size_mode_combo.addItem("Automatique", "automatic")
        self.font_size_mode_combo.addItem("Manuel", "manual")

        index = self.font_size_mode_combo.findData(self.font_size_mode)
        self.font_size_mode_combo.setCurrentIndex(index)

        self.font_size_mode_combo.currentIndexChanged.connect(
            self.change_font_size_mode
        )
        size_title = QLabel("Taille de la police")
        self.font_size_label = QLabel(
            f"Taille actuelle : {self.font_size} px"
        )

        self.font_size_slider = QSlider(Qt.Orientation.Horizontal)
        self.font_size_slider.setRange(10, 40)
        self.font_size_slider.setValue(self.font_size)
        self.font_size_slider.valueChanged.connect(
            self.change_font_size
        )
        self.font_size_slider.setEnabled(
            self.font_size_mode == "manual"
        )
        self.font_button.clicked.connect(self.select_font)

        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addSpacing(20)
        layout.addWidget(font_title)
        layout.addWidget(self.font_label)
        layout.addWidget(self.font_button)

        layout.addSpacing(25)
        layout.addWidget(size_title)
        layout.addWidget(mode_title)
        layout.addWidget(self.font_size_mode_combo)
        layout.addWidget(self.font_size_label)
        layout.addWidget(self.font_size_slider)

        layout.addSpacing(30)
        self.providers_panel = ProvidersPanel()
        layout.addWidget(self.providers_panel)

        layout.addStretch()

        # La page est plus haute que la fenêtre : on la rend défilante
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidget(page)

        self.pages.addWidget(scroll_area)



    def select_font(self):

        font_path, _ = QFileDialog.getOpenFileName(
            self,
            "Choisir une police",
            "C:/Users/FRANK/Downloads/Fonts",
            "Fichiers de police (*.ttf *.otf)"
        )

        if not font_path:
            return

        self.font_path = font_path

        self.settings.setValue("font_path", font_path)

        self.font_label.setText(
            f"Police actuelle : {Path(font_path).name}"
        )

        self.worker.update_font(font_path)



    def change_font_size(self, size):

        self.font_size = size

        self.font_size_label.setText(
            f"Taille actuelle : {size} px"
        )

        self.settings.setValue("font_size", size)

        self.worker.update_font_size(size)



    def change_font_size_mode(self, index):
        mode = self.font_size_mode_combo.itemData(index)

        self.font_size_mode = mode
        self.settings.setValue("font_size_mode", mode)

        self.font_size_slider.setEnabled(mode == "manual")

        self.worker.update_font_size_mode(mode)



    def create_import_section(self, layout):

        title = QLabel("Importer votre Webtoon")
        title.setObjectName("SectionTitle")

        description = QLabel(
            "Sélectionnez une image ou un dossier contenant un chapitre."
        )

        image_button = QPushButton("Importer une image")
        image_button.clicked.connect(self.import_image)

        chapter_button = QPushButton("Importer un chapitre")
        chapter_button.clicked.connect(self.import_chapter)

        batch_button = QPushButton("Importer plusieurs chapitres")
        batch_button.clicked.connect(self.import_batch)

        document_button = QPushButton("Importer des PDF / CBZ (un ou plusieurs)")
        document_button.clicked.connect(self.import_document)
        
        self.chapter_folder_label = QLabel(
            "Aucun chapitre sélectionné"
        )
        self.output_button = QPushButton(
            "Choisir le dossier de destination"
        )
        self.output_button.clicked.connect(
            self.select_output_folder
        )

        self.output_folder_label = QLabel(
            "Aucun dossier de destination sélectionné"
        )

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(image_button)
        layout.addWidget(chapter_button)
        layout.addWidget(batch_button)
        layout.addWidget(document_button)
        layout.addSpacing(10)
        layout.addWidget(self.chapter_folder_label)
        layout.addWidget(self.output_button)
        layout.addWidget(self.output_folder_label)
        format_label = QLabel("Format de sortie")

        self.output_format_combo = QComboBox()
        self.output_format_combo.addItem("Images (PNG)", "images")
        self.output_format_combo.addItem("CBZ", "cbz")
        self.output_format_combo.addItem("PDF", "pdf")
        self.output_format_combo.setCurrentIndex(
            max(0, self.output_format_combo.findData(self.output_format))
        )
        self.output_format_combo.currentIndexChanged.connect(
            self.change_output_format
        )

        layout.addWidget(format_label)
        layout.addWidget(self.output_format_combo)
        self.translate_button = QPushButton("Lancer la traduction")
        self.translate_button.clicked.connect(self.start_translation)
        self.translate_button.setObjectName("PrimaryButton")
        layout.addWidget(self.translate_button)
        self.stop_button = QPushButton("Arrêter la traduction")
        self.stop_button.setObjectName("DangerButton")
        self.stop_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_button.clicked.connect(self.stop_translation)
        self.stop_button.setVisible(False)
        layout.addWidget(self.stop_button)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setVisible(False)

        layout.addWidget(self.progress_bar)



    def create_language_section(self, layout):

        title = QLabel("Configuration linguistique")
        title.setObjectName("SectionTitle")

        self.source_language = QComboBox()
        self.source_language.addItems([
            "English", "French", "German",
            "Japanese", "Korean", "Chinese",
            "Spanish", "Italian"
        ])

        self.target_language = QComboBox()
        self.target_language.addItems([
            "German", "French", "English",
            "Japanese", "Korean", "Chinese",
            "Spanish", "Italian"
        ])

        self.target_language.setCurrentText("German")

        layout.addWidget(title)
        layout.addWidget(QLabel("Langue source"))
        layout.addWidget(self.source_language)

        layout.addWidget(QLabel("Langue cible"))
        layout.addWidget(self.target_language)

    
    
    def create_preview_section(self, layout):

        title = QLabel("Aperçu de la traduction")
        title.setObjectName("SectionTitle")

        preview_layout = QHBoxLayout()

        # Image originale
        original_container = QVBoxLayout()

        original_title = QLabel("Image originale")

        self.original_preview = QLabel("Aucune image sélectionnée")
        self.original_preview.setFixedWidth(400)
        self.original_preview.setMinimumHeight(300)
        self.original_preview.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self.original_preview.setStyleSheet("""
            background-color: #202430;
            border: 1px dashed #454B5C;
            border-radius: 10px;
        """)

        original_container.addWidget(original_title)
        original_container.addWidget(self.original_preview)

        # Image traduite
        translated_container = QVBoxLayout()

        translated_title = QLabel("Image traduite")

        self.translated_preview = QLabel("Le résultat apparaîtra ici")
        self.translated_preview.setFixedWidth(400)
        self.translated_preview.setMinimumHeight(300)
        self.translated_preview.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self.translated_preview.setStyleSheet("""
            background-color: #202430;
            border: 1px dashed #454B5C;
            border-radius: 10px;
        """)

        translated_container.addWidget(translated_title)
        translated_container.addWidget(self.translated_preview)

        preview_layout.addLayout(original_container)
        preview_layout.addLayout(translated_container)

        layout.addWidget(title)
        layout.addLayout(preview_layout)



    def select_output_folder(self):

        folder_path = QFileDialog.getExistingDirectory(
            self,
            "Choisir le dossier de destination",
            "",
            QFileDialog.Option.ShowDirsOnly
        )

        if folder_path:
            self.selected_output_path = folder_path

            self.output_folder_label.setText(
                f"Destination : {folder_path}"
            )



    def import_image(self):

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Sélectionner une image",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)"
        )

        if file_path:

            self.reset_selection()
            self.selected_image_path = file_path
            self.original_pixmap = QPixmap(file_path)

            if self.original_pixmap.isNull():
                QMessageBox.warning(
                    self,
                    "Erreur",
                    "Impossible de charger cette image."
                )
                return

            scaled_pixmap = self.original_pixmap.scaledToWidth(
                400,
                Qt.TransformationMode.SmoothTransformation
            )

            self.original_preview.setPixmap(scaled_pixmap)
            self.original_preview.setFixedSize(scaled_pixmap.size())



    def on_worker_ready(self):
        self.translate_button.setText("Lancer la traduction")
        self.translate_button.setEnabled(True)



    def closeEvent(self, event):

        if self.worker.isRunning():
            self.worker.stop()

        event.accept()



    def get_chapter_images(self):

        chapter_path = Path(self.selected_chapter_path)

        supported_formats = {
            ".png", ".jpg", ".jpeg", ".webp"
        }

        images = [
            file for file in chapter_path.iterdir()
            if file.is_file() and file.suffix.lower() in supported_formats
        ]

        def natural_sort_key(path):

            return [
                int(part) if part.isdigit() else part.lower()
                for part in re.split(r"(\d+)", path.name)
            ]

        images.sort(key=natural_sort_key)

        return images



    def get_batch_chapters(self):

        batch_path = Path(self.selected_batch_path)

        chapters = []

        chapter_folders = [
            folder for folder in batch_path.iterdir()
            if folder.is_dir()
        ]

        def natural_sort_key(path):
            return [
                int(part) if part.isdigit() else part.lower()
                for part in re.split(r"(\d+)", path.name)
            ]

        chapter_folders.sort(key=natural_sort_key)

        for folder in chapter_folders:

            supported_formats = {
                ".png", ".jpg", ".jpeg", ".webp"
            }

            images = [
                file for file in folder.iterdir()
                if file.is_file()
                and file.suffix.lower() in supported_formats
            ]

            images.sort(key=natural_sort_key)

            if images:
                chapters.append(images)

        return chapters


    
    def start_translation(self):

        source_language = self.source_language.currentText()
        target_language = self.target_language.currentText()

        if source_language == target_language:
            QMessageBox.warning(
                self,
                "Langues identiques",
                "Veuillez sélectionner deux langues différentes."
            )
            return

        if not self.selected_output_path:
            QMessageBox.warning(
                self,
                "Destination manquante",
                "Veuillez choisir un dossier de destination."
            )
            return

        # Mode documents (un ou plusieurs PDF / CBZ)
        if self.selected_document_paths:

            self.translate_button.setEnabled(False)
            self.translate_button.setText("Préparation des documents...")

            # La barre représente l'ensemble des documents : chaque
            # document vaut 1000 points, répartis sur ses pages
            self.progress_bar.setMaximum(
                len(self.selected_document_paths) * 1000
            )
            self.progress_bar.setValue(0)
            self.progress_bar.setVisible(True)

            self.chapter_report = {
                "successful": 0,
                "failed": 0,
                "details": ""
            }

            self.worker.submit_documents(
                self.selected_document_paths,
                source_language,
                target_language,
                self.selected_output_path,
                self.output_format
            )
            return

        # Mode plusieurs chapitres
        if self.selected_batch_path:

            chapters = self.get_batch_chapters()

            if not chapters:
                QMessageBox.warning(
                    self,
                    "Aucun chapitre",
                    "Aucun chapitre contenant des images n'a été trouvé."
                )
                return

            total_images = sum(len(chapter) for chapter in chapters)

            self.translate_button.setEnabled(False)
            self.translate_button.setText(
                f"Préparation : {len(chapters)} chapitres..."
            )

            self.progress_bar.setValue(0)
            self.progress_bar.setMaximum(total_images)
            self.progress_bar.setVisible(True)

            self.worker.submit_batch(
                chapters,
                source_language,
                target_language,
                self.selected_output_path
            )

        # Mode chapitre
        elif self.selected_chapter_path:

            images = self.get_chapter_images()

            if not images:
                QMessageBox.warning(
                    self,
                    "Aucune image",
                    "Aucune image compatible trouvée dans ce dossier."
                )
                return

            self.translate_button.setEnabled(False)
            self.translate_button.setText(
                f"Préparation : {len(images)} images..."
            )

            self.progress_bar.setValue(0)
            self.progress_bar.setVisible(True)
            self.progress_bar.setMaximum(len(images))

            self.chapter_report = {
                "successful": 0,
                "failed": 0,
                "details": ""
            }

            self.worker.submit_chapter(
                images,
                source_language,
                target_language,
                self.selected_output_path
            )

        # Mode image individuelle
        elif self.selected_image_path:

            self.translate_button.setEnabled(False)
            self.translate_button.setText("Traduction en cours...")

            self.worker.submit(
                self.selected_image_path,
                source_language,
                target_language,
                self.selected_output_path
            )

        else:
            QMessageBox.warning(
                self,
                "Fichier manquant",
                "Veuillez importer une image ou un chapitre."
            )



    def on_translation_finished_preview(self, image_path):

        translated_pixmap = QPixmap(image_path)

        if translated_pixmap.isNull():
            return

        scaled_pixmap = translated_pixmap.scaledToWidth(
            400,
            Qt.TransformationMode.SmoothTransformation
        )

        self.translated_preview.setPixmap(scaled_pixmap)
        self.translated_preview.setFixedSize(scaled_pixmap.size())



    def on_translation_finished(self, image_path):

        self.on_translation_finished_preview(image_path)

        self.translate_button.setText("Lancer la traduction")
        self.translate_button.setEnabled(True)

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

        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(current)

        self.translate_button.setText(
            f"Chapitre {current_chapter}/{total_chapters} "
            f"— Image {current}/{total}"
        )



    def on_chapter_progress(self, current, total, image_path):

        self.translate_button.setText(
            f"Traduction : {current}/{total}"
        )
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(current)

        self.on_translation_finished_preview(image_path)


    def on_chapter_finished(self, image_path):

        self.translate_button.setEnabled(True)
        self.translate_button.setText("Lancer la traduction")
        self.progress_bar.setVisible(False)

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

        QMessageBox.information(
            self,
            "Bilan de la traduction",
            message
        )

        self.on_translation_finished_preview(image_path)



    def on_batch_finished(
        self,
        successful_chapters,
        failed_chapters,
        successful_images,
        failed_images,
        details
    ):

        self.translate_button.setEnabled(True)
        self.translate_button.setText("Lancer la traduction")
        self.progress_bar.setVisible(False)

        message = (
            "Traitement par lots terminé !\n\n"
            f"Chapitres réussis : {successful_chapters}\n"
            f"Chapitres avec erreurs : {failed_chapters}\n\n"
            f"Images réussies : {successful_images}\n"
            f"Images échouées : {failed_images}"
        )

        if failed_images > 0:
            message += f"\n\nDétails des erreurs :\n{details}"

        QMessageBox.information(
            self,
            "Bilan du traitement par lots",
            message
        )



    def on_translation_error(self, error):

        self.progress_bar.setVisible(False)
        QMessageBox.critical(
            self,
            "Erreur de traduction",
            f"Une erreur est survenue :\n{error}"
        )

        self.translate_button.setText("Lancer la traduction")
        self.translate_button.setEnabled(True)



    def import_chapter(self):

        folder_path = QFileDialog.getExistingDirectory(
            self,
            "Sélectionner le dossier du chapitre"
        )

        if folder_path:
            self.reset_selection()
            self.selected_chapter_path = folder_path

            self.chapter_folder_label.setText(
                f"Chapitre : {folder_path}"
            )



    def import_batch(self):

        folder_path = QFileDialog.getExistingDirectory(
            self,
            "Sélectionner le dossier contenant les chapitres"
        )

        if folder_path:
            self.reset_selection()
            self.selected_batch_path = folder_path

            self.chapter_folder_label.setText(
                f"Lot de chapitres : {folder_path}"
            )

    def reset_selection(self):
        self.selected_image_path = None
        self.selected_chapter_path = None
        self.selected_batch_path = None
        self.selected_document_paths = []

    def import_document(self):
        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Sélectionner un ou plusieurs PDF / CBZ",
            "",
            "Documents (*.pdf *.cbz *.zip)"
        )

        if not file_paths:
            return

        # Tri naturel : « chapitre 2 » avant « chapitre 10 »
        file_paths.sort(
            key=lambda path: [
                int(part) if part.isdigit() else part.lower()
                for part in re.split(r"(\d+)", Path(path).name)
            ]
        )

        self.reset_selection()
        self.selected_document_paths = file_paths

        if len(file_paths) == 1:
            self.chapter_folder_label.setText(f"Document : {file_paths[0]}")
        else:
            names = ", ".join(Path(path).name for path in file_paths[:3])

            if len(file_paths) > 3:
                names += f"... (+{len(file_paths) - 3})"

            self.chapter_folder_label.setText(
                f"{len(file_paths)} documents, dans cet ordre : {names}"
            )

    def change_output_format(self, index):
        self.output_format = self.output_format_combo.itemData(index)
        self.settings.setValue("output_format", self.output_format)

    def on_worker_status(self, message):
        self.translate_button.setText(message)

    def on_document_progress(
        self,
        document_index,
        document_count,
        page,
        total_pages,
        image_path
    ):

        done = (document_index - 1) * 1000 + int(page / total_pages * 1000)

        self.progress_bar.setMaximum(document_count * 1000)
        self.progress_bar.setValue(done)

        if document_count > 1:
            self.translate_button.setText(
                f"Document {document_index}/{document_count} "
                f"— Page {page}/{total_pages}"
            )
        else:
            self.translate_button.setText(f"Traduction : {page}/{total_pages}")

        if image_path:
            self.on_translation_finished_preview(image_path)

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
        self.translate_button.setEnabled(True)
        self.translate_button.setText("Lancer la traduction")
        self.progress_bar.setVisible(False)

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

        QMessageBox.information(self, "Bilan du traitement", message)

        if last_image and Path(last_image).exists():
            self.on_translation_finished_preview(last_image)

    def stop_translation(self):
        self.stop_button.setEnabled(False)
        self.stop_button.setText("Arrêt en cours...")
        self.translate_button.setText("Arrêt en cours...")
        self.worker.cancel()

    def on_task_started(self):
        self.stop_button.setText("Arrêter la traduction")
        self.stop_button.setEnabled(True)
        self.stop_button.setVisible(True)

    def on_task_ended(self):
        self.stop_button.setVisible(False)

    def on_cancelled(self, message):
        self.progress_bar.setVisible(False)
        self.translate_button.setText("Lancer la traduction")
        self.translate_button.setEnabled(True)
        QMessageBox.information(self, "Traduction arrêtée", message)