
from pathlib import Path
import re
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QGridLayout,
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

from PySide6.QtCore import Qt, QSettings, QTimer
from PySide6.QtGui import QPixmap

from gui.styles import (
    THEMES,
    DEFAULT_THEME,
    build_stylesheet,
    swatch_stylesheet,
    theme_names
)
from documents.quality import DEFAULT_QUALITY, QUALITY_PRESETS
from gui.workers import TranslationWorker
from gui.providers_panel import ProvidersPanel


# (nom affiché, nom envoyé à l'IA)
LANGUAGES = [
    ("Anglais", "English"),
    ("Français", "French"),
    ("Allemand", "German"),
    ("Japonais", "Japanese"),
    ("Coréen", "Korean"),
    ("Chinois", "Chinese"),
    ("Espagnol", "Spanish"),
    ("Italien", "Italian"),
]


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Webtoon Translator")
        self.resize(1380, 860)
        self.setMinimumSize(1100, 680)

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

        # Performance : préréglage vitesse / netteté et cache de traduction
        self.quality = self.settings.value("quality", DEFAULT_QUALITY)

        if self.quality not in QUALITY_PRESETS:
            self.quality = DEFAULT_QUALITY

        self.cache_enabled = str(
            self.settings.value("translation_cache", True)
        ).lower() in ("true", "1")

        # Pages en échec relançables, et langues utilisées lors du dernier
        # travail (la relance doit traduire dans les mêmes langues)
        self.failure_count = 0
        self.last_languages = None

        # Apparence
        self.theme_name = self.settings.value("theme", DEFAULT_THEME)
        self.sidebar_collapsed = str(
            self.settings.value("sidebar_collapsed", False)
        ).lower() in ("true", "1")
        self.preview_mode = self.settings.value("preview_mode", "compare")
        self.translated_pixmap = None

        # Redimensionne les aperçus avec un léger délai (fluidité)
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(120)
        self.preview_timer.timeout.connect(self.refresh_previews)

        self.setStyleSheet(build_stylesheet(self.theme_name))

        # Worker permanent pour les traductions
        self.worker = TranslationWorker(
            font_path=self.font_path,
            font_size=self.font_size,
            font_size_mode=self.font_size_mode,
            quality=self.quality,
            cache_enabled=self.cache_enabled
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
        self.worker.failures_signal.connect(self.on_failures_changed)
        self.worker.retry_progress_signal.connect(self.on_retry_progress)
        self.worker.retry_finished_signal.connect(self.on_retry_finished)
        self.worker.cache_info_signal.connect(self.on_cache_info)

        # Création de l'interface
        self.create_interface()

        self.translate_button.setEnabled(False)
        self.translate_button.setText("Initialisation des modèles...")

        # Démarrage du worker
        self.worker.start()



    # ------------------------------------------------------------------
    # Thème
    # ------------------------------------------------------------------

    def apply_theme(self, name, save=True):

        if name not in THEMES:
            name = DEFAULT_THEME

        self.theme_name = name
        self.setStyleSheet(build_stylesheet(name))

        if save:
            self.settings.setValue("theme", name)

        buttons = getattr(self, "theme_buttons", None)

        if buttons:
            for key, button in buttons.items():
                button.setChecked(key == name)
                button.setStyleSheet(swatch_stylesheet(key, key == name))



    # ------------------------------------------------------------------
    # Construction de l'interface
    # ------------------------------------------------------------------

    def make_card(self, title, step=None, accent=False):
        """Crée une carte avec un titre. Retourne (carte, layout du contenu)."""

        card = QFrame()
        card.setObjectName("CardAccent" if accent else "Card")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 20)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)

        if step is not None:
            badge = QLabel(str(step))
            badge.setObjectName("StepBadge")
            badge.setFixedSize(26, 26)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            header.addWidget(badge)

        card_title = QLabel(title.upper())
        card_title.setObjectName("CardTitle")
        header.addWidget(card_title)
        header.addStretch()

        layout.addLayout(header)

        return card, layout

    def make_segments(self, entries, current, on_change):
        """Boutons segmentés (un seul actif). entries = [(texte, valeur)]."""

        row = QHBoxLayout()
        row.setSpacing(0)

        group = QButtonGroup(self)
        group.setExclusive(True)

        for position, (text, value) in enumerate(entries):

            button = QPushButton(text)
            button.setObjectName("Segment")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)

            if position == 0:
                button.setProperty("position", "first")
            elif position == len(entries) - 1:
                button.setProperty("position", "last")

            button.setProperty("value", value)
            button.setChecked(value == current)
            button.clicked.connect(
                lambda checked=False, v=value: on_change(v)
            )

            group.addButton(button)
            row.addWidget(button)

        return row, group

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

        self.set_sidebar_collapsed(self.sidebar_collapsed, save=False)
        self.set_preview_mode(self.preview_mode, save=False)

        # Applique le thème une fois tous les widgets créés
        self.apply_theme(self.theme_name, save=False)



    def create_sidebar(self, main_layout):

        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")

        layout = QVBoxLayout(self.sidebar)
        layout.setContentsMargins(14, 22, 14, 14)
        layout.setSpacing(8)

        # Logo + titre
        brand = QHBoxLayout()
        brand.setSpacing(12)

        logo = QLabel("訳")
        logo.setObjectName("Logo")
        logo.setFixedSize(46, 46)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.sidebar_titles = QWidget()
        titles = QVBoxLayout(self.sidebar_titles)
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(0)

        title = QLabel("WEBTOON")
        title.setObjectName("AppTitle")

        title_accent = QLabel("TRANSLATOR")
        title_accent.setObjectName("AppTitleAccent")

        titles.addWidget(title)
        titles.addWidget(title_accent)

        brand.addWidget(logo)
        brand.addWidget(self.sidebar_titles)
        brand.addStretch()

        layout.addLayout(brand)
        layout.addSpacing(6)

        bar = QFrame()
        bar.setObjectName("AccentBar")
        bar.setFixedHeight(6)
        layout.addWidget(bar)

        layout.addSpacing(18)

        # Navigation : (symbole, texte, index de page ou None)
        items = [
            ("⌂", "Tableau de bord", 0),
            ("✎", "Traduction", None),
            ("⟲", "Historique", None),
            ("⚙", "Paramètres", 1),
        ]

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        self.nav_buttons = []

        for position, (glyph, name, page_index) in enumerate(items):

            button = QPushButton()
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)

            if page_index is not None:
                button.clicked.connect(
                    lambda checked=False, p=page_index: self.pages.setCurrentIndex(p)
                )
            else:
                # Désactivé tant que la page n'existe pas
                button.setEnabled(False)

            self.nav_group.addButton(button)
            layout.addWidget(button)

            self.nav_buttons.append((button, glyph, name))

            if position == 0:
                button.setChecked(True)

        layout.addStretch()

        self.version_label = QLabel("Version 1.0.0")
        self.version_label.setObjectName("Muted")
        layout.addWidget(self.version_label)

        self.collapse_button = QPushButton()
        self.collapse_button.setObjectName("IconButton")
        self.collapse_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.collapse_button.clicked.connect(
            lambda: self.set_sidebar_collapsed(not self.sidebar_collapsed)
        )
        layout.addWidget(self.collapse_button)

        main_layout.addWidget(self.sidebar)

    def set_sidebar_collapsed(self, collapsed, save=True):

        self.sidebar_collapsed = bool(collapsed)

        self.sidebar.setFixedWidth(82 if collapsed else 244)
        self.sidebar_titles.setVisible(not collapsed)
        self.version_label.setVisible(not collapsed)

        for button, glyph, name in self.nav_buttons:

            button.setText(glyph if collapsed else f"{glyph}   {name}")
            button.setToolTip(name if collapsed else "")

        self.collapse_button.setText("»" if collapsed else "«  Réduire")
        self.collapse_button.setToolTip(
            "Agrandir la barre latérale" if collapsed
            else "Réduire la barre latérale"
        )

        if save:
            self.settings.setValue("sidebar_collapsed", self.sidebar_collapsed)

        self.preview_timer.start()



    def create_dashboard(self):

        content = QWidget()
        root = QVBoxLayout(content)

        root.setContentsMargins(36, 30, 36, 30)
        root.setSpacing(22)

        # En-tête
        header = QHBoxLayout()

        titles = QVBoxLayout()
        titles.setSpacing(2)

        heading = QLabel("TABLEAU DE BORD")
        heading.setObjectName("SectionTitle")

        description = QLabel(
            "Traduisez vos Webtoons grâce à l'intelligence artificielle."
        )
        description.setObjectName("Muted")

        titles.addWidget(heading)
        titles.addWidget(description)

        chip = QLabel("⚡  1 requête IA par page")
        chip.setObjectName("Chip")
        chip.setToolTip(
            "Le regroupement des textes et la traduction se font dans "
            "une seule requête par page, pour réduire les coûts."
        )

        header.addLayout(titles)
        header.addStretch()
        header.addWidget(chip, alignment=Qt.AlignmentFlag.AlignTop)

        root.addLayout(header)

        # Corps : réglages à gauche, aperçu à droite
        body = QHBoxLayout()
        body.setSpacing(22)

        left_widget = QWidget()
        left_widget.setFixedWidth(410)

        left = QVBoxLayout(left_widget)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(16)

        self.create_import_section(left)
        self.create_language_section(left)
        self.create_output_section(left)
        self.create_action_section(left)
        left.addStretch()

        body.addWidget(left_widget, alignment=Qt.AlignmentFlag.AlignTop)

        self.create_preview_section(body)

        root.addLayout(body, 1)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidget(content)

        self.pages.addWidget(scroll_area)



    def create_import_section(self, layout):

        card, body = self.make_card("Importer", step=1)

        grid = QGridLayout()
        grid.setSpacing(10)

        entries = [
            ("Image", self.import_image,
             "Traduire une seule image"),
            ("Chapitre", self.import_chapter,
             "Traduire toutes les images d'un dossier"),
            ("Plusieurs chapitres", self.import_batch,
             "Traduire un dossier contenant plusieurs chapitres"),
            ("PDF / CBZ", self.import_document,
             "Importer un ou plusieurs fichiers PDF / CBZ"),
        ]

        for index, (text, handler, tip) in enumerate(entries):

            button = QPushButton(text)
            button.setObjectName("ImportButton")
            button.setToolTip(tip)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(handler)

            grid.addWidget(button, index // 2, index % 2)

        body.addLayout(grid)

        self.chapter_folder_label = QLabel("Aucune sélection")
        self.chapter_folder_label.setObjectName("Selection")
        self.chapter_folder_label.setWordWrap(True)

        body.addWidget(self.chapter_folder_label)

        layout.addWidget(card)



    def create_language_section(self, layout):

        card, body = self.make_card("Langues", step=2)

        row = QHBoxLayout()
        row.setSpacing(10)

        self.source_language = QComboBox()
        self.target_language = QComboBox()

        for combo in (self.source_language, self.target_language):
            for label, value in LANGUAGES:
                combo.addItem(label, value)

        self.source_language.setCurrentIndex(
            self.source_language.findData("English")
        )
        self.target_language.setCurrentIndex(
            self.target_language.findData("German")
        )

        source_column = QVBoxLayout()
        source_column.setSpacing(4)

        source_label = QLabel("LANGUE SOURCE")
        source_label.setObjectName("FieldLabel")

        source_column.addWidget(source_label)
        source_column.addWidget(self.source_language)

        target_column = QVBoxLayout()
        target_column.setSpacing(4)

        target_label = QLabel("LANGUE CIBLE")
        target_label.setObjectName("FieldLabel")

        target_column.addWidget(target_label)
        target_column.addWidget(self.target_language)

        swap_button = QPushButton("⇄")
        swap_button.setObjectName("SwapButton")
        swap_button.setFixedSize(34, 34)
        swap_button.setToolTip("Inverser les langues")
        swap_button.setCursor(Qt.CursorShape.PointingHandCursor)
        swap_button.clicked.connect(self.swap_languages)

        row.addLayout(source_column, 1)
        row.addWidget(swap_button, alignment=Qt.AlignmentFlag.AlignBottom)
        row.addLayout(target_column, 1)

        body.addLayout(row)

        layout.addWidget(card)

    def swap_languages(self):

        source = self.source_language.currentData()
        target = self.target_language.currentData()

        self.source_language.setCurrentIndex(
            self.source_language.findData(target)
        )
        self.target_language.setCurrentIndex(
            self.target_language.findData(source)
        )



    def create_output_section(self, layout):

        card, body = self.make_card("Sortie", step=3)

        self.output_button = QPushButton("Choisir le dossier de destination")
        self.output_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.output_button.clicked.connect(self.select_output_folder)

        self.output_folder_label = QLabel(
            "Aucun dossier de destination sélectionné"
        )
        self.output_folder_label.setObjectName("Selection")
        self.output_folder_label.setWordWrap(True)

        format_label = QLabel("FORMAT DE SORTIE")
        format_label.setObjectName("FieldLabel")

        segments, self.format_group = self.make_segments(
            [("Images PNG", "images"), ("CBZ", "cbz"), ("PDF", "pdf")],
            self.output_format,
            self.change_output_format
        )

        body.addWidget(self.output_button)
        body.addWidget(self.output_folder_label)
        body.addSpacing(4)
        body.addWidget(format_label)
        body.addLayout(segments)

        layout.addWidget(card)



    def create_action_section(self, layout):

        self.translate_button = QPushButton("Lancer la traduction")
        self.translate_button.setObjectName("PrimaryButton")
        self.translate_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.translate_button.clicked.connect(self.start_translation)

        self.stop_button = QPushButton("Arrêter la traduction")
        self.stop_button.setObjectName("DangerButton")
        self.stop_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_button.clicked.connect(self.stop_translation)
        self.stop_button.setVisible(False)

        # Visible seulement quand le dernier travail a laissé des pages en
        # échec : elles seules sont retraitées (pas de nouvel OCR du reste)
        self.retry_button = QPushButton("Relancer les pages en échec")
        self.retry_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retry_button.setToolTip(
            "Retraite uniquement les pages qui ont échoué, sans refaire "
            "les pages déjà traduites."
        )
        self.retry_button.clicked.connect(self.start_retry)
        self.retry_button.setVisible(False)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)

        layout.addWidget(self.translate_button)
        layout.addWidget(self.retry_button)
        layout.addWidget(self.stop_button)
        layout.addWidget(self.progress_bar)



    def create_preview_section(self, layout):

        card, body = self.make_card("Aperçu", accent=True)
        card.setMinimumHeight(560)

        # Sélecteur de vue, à droite du titre
        segments, self.preview_group = self.make_segments(
            [
                ("Original", "original"),
                ("Traduit", "translated"),
                ("Comparer", "compare"),
            ],
            self.preview_mode,
            self.set_preview_mode
        )

        header_row = body.itemAt(0).layout()
        header_row.addLayout(segments)

        self.original_preview = QLabel()
        self.original_preview.setObjectName("Preview")
        self.original_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.translated_preview = QLabel()
        self.translated_preview.setObjectName("Preview")
        self.translated_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.original_container = self._preview_column(
            "ORIGINAL", self.original_preview
        )
        self.translated_container = self._preview_column(
            "TRADUIT", self.translated_preview
        )

        inner = QWidget()
        inner_layout = QHBoxLayout(inner)
        inner_layout.setContentsMargins(0, 0, 0, 0)
        inner_layout.setSpacing(14)
        inner_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        inner_layout.addWidget(self.original_container)
        inner_layout.addWidget(self.translated_container)
        inner_layout.addStretch()

        self.preview_scroll = QScrollArea()
        self.preview_scroll.setObjectName("PreviewScroll")
        self.preview_scroll.setWidgetResizable(True)
        self.preview_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.preview_scroll.setWidget(inner)

        body.addWidget(self.preview_scroll, 1)

        layout.addWidget(card, 1)

        self.refresh_previews()

    def _preview_column(self, caption, label):

        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        caption_label = QLabel(caption)
        caption_label.setObjectName("PreviewCaption")

        layout.addWidget(caption_label)
        layout.addWidget(label)
        layout.addStretch()

        return column

    def set_preview_mode(self, mode, save=True):

        if mode not in ("original", "translated", "compare"):
            mode = "compare"

        self.preview_mode = mode

        self.original_container.setVisible(mode in ("original", "compare"))
        self.translated_container.setVisible(mode in ("translated", "compare"))

        for button in self.preview_group.buttons():
            button.setChecked(button.property("value") == mode)

        if save:
            self.settings.setValue("preview_mode", mode)

        self.refresh_previews()

    def _preview_width(self):

        available = max(220, self.preview_scroll.viewport().width() - 6)

        if self.preview_mode == "compare":
            return max(180, (available - 14) // 2 - 4)

        return min(available, 620)

    def _show_pixmap(self, label, pixmap, width, placeholder):

        if pixmap is None or pixmap.isNull():

            label.setPixmap(QPixmap())
            label.setText(placeholder)
            label.setFixedSize(width, min(380, int(width * 1.3)))
            return

        scaled = pixmap.scaledToWidth(
            max(1, width - 4),
            Qt.TransformationMode.SmoothTransformation
        )

        label.setText("")
        label.setPixmap(scaled)
        label.setFixedSize(width, scaled.height() + 4)

    def refresh_previews(self):

        # Le premier appel a lieu avant que la fenêtre ait sa taille finale
        if not hasattr(self, "preview_scroll"):
            return

        width = self._preview_width()

        self._show_pixmap(
            self.original_preview,
            self.original_pixmap,
            width,
            "Aucune image sélectionnée"
        )

        self._show_pixmap(
            self.translated_preview,
            self.translated_pixmap,
            width,
            "Le résultat apparaîtra ici"
        )

    def resizeEvent(self, event):

        super().resizeEvent(event)

        # Évite de redimensionner les images à chaque pixel déplacé
        self.preview_timer.start()

    def showEvent(self, event):

        super().showEvent(event)

        self.preview_timer.start()



    def create_settings_page(self):

        page = QWidget()
        page.setMaximumWidth(900)

        layout = QVBoxLayout(page)

        layout.setContentsMargins(36, 30, 36, 30)
        layout.setSpacing(18)

        heading = QLabel("PARAMÈTRES")
        heading.setObjectName("SectionTitle")

        description = QLabel(
            "Personnalisez l'apparence de l'application et de vos traductions."
        )
        description.setObjectName("Muted")

        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addSpacing(6)

        # --- Apparence ---
        theme_card, theme_body = self.make_card("Apparence")

        theme_label = QLabel("THÈME")
        theme_label.setObjectName("FieldLabel")

        theme_row = QHBoxLayout()
        theme_row.setSpacing(12)

        self.theme_buttons = {}

        for key in theme_names():

            button = QPushButton(THEMES[key]["label"])
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(70)
            button.clicked.connect(
                lambda checked=False, k=key: self.apply_theme(k)
            )

            self.theme_buttons[key] = button
            theme_row.addWidget(button)

        theme_body.addWidget(theme_label)
        theme_body.addLayout(theme_row)

        layout.addWidget(theme_card)

        # --- Police ---
        font_card, font_body = self.make_card("Police de traduction")

        self.font_label = QLabel("Police actuelle : Par défaut")
        self.font_label.setObjectName("Selection")

        if self.font_path:
            self.font_label.setText(
                f"Police actuelle : {Path(self.font_path).name}"
            )

        self.font_button = QPushButton("Choisir une police")
        self.font_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.font_button.clicked.connect(self.select_font)

        mode_title = QLabel("MODE DE DIMENSIONNEMENT")
        mode_title.setObjectName("FieldLabel")

        self.font_size_mode_combo = QComboBox()
        self.font_size_mode_combo.addItem("Automatique", "automatic")
        self.font_size_mode_combo.addItem("Manuel", "manual")

        index = self.font_size_mode_combo.findData(self.font_size_mode)
        self.font_size_mode_combo.setCurrentIndex(max(0, index))

        self.font_size_mode_combo.currentIndexChanged.connect(
            self.change_font_size_mode
        )

        self.font_size_label = QLabel(
            f"Taille actuelle : {self.font_size} px"
        )
        self.font_size_label.setObjectName("Muted")

        self.font_size_slider = QSlider(Qt.Orientation.Horizontal)
        self.font_size_slider.setRange(10, 40)
        self.font_size_slider.setValue(self.font_size)
        self.font_size_slider.valueChanged.connect(
            self.change_font_size
        )
        self.font_size_slider.setEnabled(
            self.font_size_mode == "manual"
        )

        font_body.addWidget(self.font_label)
        font_body.addWidget(self.font_button)
        font_body.addSpacing(6)
        font_body.addWidget(mode_title)
        font_body.addWidget(self.font_size_mode_combo)
        font_body.addWidget(self.font_size_label)
        font_body.addWidget(self.font_size_slider)

        layout.addWidget(font_card)

        # --- Performance ---
        perf_card, perf_body = self.make_card("Performance")

        quality_title = QLabel("QUALITÉ DES PAGES")
        quality_title.setObjectName("FieldLabel")

        self.quality_combo = QComboBox()

        for key, preset in QUALITY_PRESETS.items():
            self.quality_combo.addItem(
                f"{preset['label']}  ({preset['pdf_width']} px)", key
            )

        self.quality_combo.setCurrentIndex(
            max(0, self.quality_combo.findData(self.quality))
        )
        self.quality_combo.currentIndexChanged.connect(self.change_quality)

        quality_hint = QLabel(
            "Largeur des pages extraites d'un PDF : plus elle est grande, "
            "plus le texte est net, mais plus l'OCR et l'export sont lents. "
            "Les pages d'un CBZ ou d'un dossier gardent leur taille d'origine."
        )
        quality_hint.setObjectName("Muted")
        quality_hint.setWordWrap(True)

        cache_title = QLabel("CACHE DE TRADUCTION")
        cache_title.setObjectName("FieldLabel")

        self.cache_combo = QComboBox()
        self.cache_combo.addItem("Activé : réutiliser les textes déjà traduits", True)
        self.cache_combo.addItem("Désactivé : tout redemander à l'IA", False)
        self.cache_combo.setCurrentIndex(0 if self.cache_enabled else 1)
        self.cache_combo.currentIndexChanged.connect(self.change_cache_enabled)

        self.cache_info_label = QLabel(
            "Un texte déjà traduit (mêmes langues, même fournisseur) n'est "
            "pas redemandé à l'IA lors d'une relance."
        )
        self.cache_info_label.setObjectName("Muted")
        self.cache_info_label.setWordWrap(True)

        self.cache_clear_button = QPushButton("Vider le cache de traduction")
        self.cache_clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cache_clear_button.clicked.connect(self.clear_translation_cache)

        perf_body.addWidget(quality_title)
        perf_body.addWidget(self.quality_combo)
        perf_body.addWidget(quality_hint)
        perf_body.addSpacing(6)
        perf_body.addWidget(cache_title)
        perf_body.addWidget(self.cache_combo)
        perf_body.addWidget(self.cache_info_label)
        perf_body.addWidget(self.cache_clear_button)

        layout.addWidget(perf_card)

        # --- Fournisseurs IA ---
        providers_card, providers_body = self.make_card("Fournisseurs IA")

        self.providers_panel = ProvidersPanel()
        providers_body.addWidget(self.providers_panel)

        layout.addWidget(providers_card)

        layout.addStretch()

        # La page est plus haute que la fenêtre : on la rend défilante
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidget(page)

        self.pages.addWidget(scroll_area)



    def import_image(self):

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Sélectionner une image",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)"
        )

        if file_path:

            pixmap = QPixmap(file_path)

            if pixmap.isNull():
                QMessageBox.warning(
                    self,
                    "Erreur",
                    "Impossible de charger cette image."
                )
                return

            self.reset_selection()
            self.selected_image_path = file_path
            self.original_pixmap = pixmap
            self.translated_pixmap = None

            self.chapter_folder_label.setText(f"Image : {file_path}")

            if self.preview_mode == "translated":
                self.set_preview_mode("compare")
            else:
                self.refresh_previews()



    def on_translation_finished_preview(self, image_path):

        translated_pixmap = QPixmap(image_path)

        if translated_pixmap.isNull():
            return

        self.translated_pixmap = translated_pixmap

        if self.preview_mode == "original":
            self.set_preview_mode("compare")
        else:
            self.refresh_previews()



    def change_quality(self, index):

        self.quality = self.quality_combo.itemData(index)
        self.settings.setValue("quality", self.quality)
        self.worker.update_quality(self.quality)



    def change_cache_enabled(self, index):

        self.cache_enabled = bool(self.cache_combo.itemData(index))
        self.settings.setValue("translation_cache", self.cache_enabled)
        self.worker.set_cache_enabled(self.cache_enabled)



    def clear_translation_cache(self):

        answer = QMessageBox.question(
            self,
            "Vider le cache",
            "Supprimer toutes les traductions gardées en cache ?\n\n"
            "Les prochains textes seront de nouveau demandés à l'IA."
        )

        if answer == QMessageBox.StandardButton.Yes:
            self.worker.clear_cache()



    def on_cache_info(self, count):

        self.cache_info_label.setText(
            f"{count} traduction(s) en cache. Un texte déjà traduit (mêmes "
            "langues, même fournisseur) n'est pas redemandé à l'IA lors "
            "d'une relance."
        )



    def on_failures_changed(self, count):

        self.failure_count = count

        self.retry_button.setVisible(count > 0)

        if count > 0:
            self.retry_button.setText(
                f"Relancer les {count} page(s) en échec"
            )



    def start_retry(self):

        if not self.last_languages or self.failure_count == 0:
            return

        source_language, target_language = self.last_languages

        self.translate_button.setEnabled(False)
        self.retry_button.setEnabled(False)
        self.translate_button.setText("Relance des pages en échec...")

        self.progress_bar.setMaximum(self.failure_count)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)

        self.worker.submit_retry(source_language, target_language)



    def on_retry_progress(self, current, total, image_path):

        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(current)

        self.translate_button.setText(f"Relance : {current}/{total}")

        if image_path:
            self.on_translation_finished_preview(image_path)



    def on_retry_finished(self, fixed, still_failed, details, last_image):

        self.translate_button.setEnabled(True)
        self.translate_button.setText("Lancer la traduction")
        self.progress_bar.setVisible(False)

        message = (
            "Relance terminée !\n\n"
            f"Pages corrigées : {fixed}\n"
            f"Pages toujours en échec : {still_failed}"
        )

        if still_failed > 0:
            message += f"\n\nDétails des erreurs :\n{details}"

        QMessageBox.information(self, "Bilan de la relance", message)

        if last_image and Path(last_image).exists():
            self.on_translation_finished_preview(last_image)



    def change_output_format(self, fmt):

        self.output_format = fmt
        self.settings.setValue("output_format", fmt)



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

        source_language = self.source_language.currentData()
        target_language = self.target_language.currentData()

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

        self.last_languages = (source_language, target_language)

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

        if pages_failed > 0 and self.failure_count > 0:
            message += (
                "\n\nUtilisez « Relancer les pages en échec » pour "
                "retraiter uniquement ces pages : le fichier final sera "
                "recréé. (Les fichiers de travail sont gardés dans le "
                "dossier _work en attendant.)"
            )

        QMessageBox.information(self, "Bilan du traitement", message)

        if last_image and Path(last_image).exists():
            self.on_translation_finished_preview(last_image)



    def stop_translation(self):
        self.stop_button.setEnabled(False)
        self.stop_button.setText("Arrêt en cours...")
        self.translate_button.setText("Arrêt en cours...")
        self.worker.cancel()



    def on_task_started(self):
        self.retry_button.setEnabled(False)
        self.stop_button.setText("Arrêter la traduction")
        self.stop_button.setEnabled(True)
        self.stop_button.setVisible(True)



    def on_task_ended(self):
        self.stop_button.setVisible(False)
        self.retry_button.setEnabled(True)



    def on_cancelled(self, message):
        self.progress_bar.setVisible(False)
        self.translate_button.setText("Lancer la traduction")
        self.translate_button.setEnabled(True)
        QMessageBox.information(self, "Traduction arrêtée", message)
