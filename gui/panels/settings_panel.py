"""Page Paramètres : apparence, police, performance, journal, fournisseurs."""

from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QSlider, QVBoxLayout, QWidget
)

from core.app_logging import LOG_FILE
from documents.quality import DEFAULT_QUALITY, QUALITY_PRESETS
from gui.providers_panel import ProvidersPanel
from gui.styles import THEMES, swatch_stylesheet, theme_names
from gui.widgets import make_button, make_card, make_label, setting_bool


class SettingsPanel(QWidget):

    theme_selected = Signal(str)
    font_changed = Signal(str)
    font_size_changed = Signal(int)
    font_mode_changed = Signal(str)
    quality_changed = Signal(str)
    cache_changed = Signal(bool)
    cache_clear_requested = Signal()

    def __init__(self, settings):
        super().__init__()
        self.settings = settings

        self.font_path = settings.value("font_path", None)
        self.font_size = int(settings.value("font_size", 20))
        self.font_size_mode = settings.value("font_size_mode", "automatic")
        self.quality = settings.value("quality", DEFAULT_QUALITY)

        if self.quality not in QUALITY_PRESETS:
            self.quality = DEFAULT_QUALITY

        self.cache_enabled = setting_bool(settings, "translation_cache", True)

        self.setMaximumWidth(900)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 30)
        layout.setSpacing(18)

        layout.addWidget(make_label("PARAMÈTRES", "SectionTitle"))
        layout.addWidget(make_label(
            "Personnalisez l'apparence de l'application et de vos traductions.",
            "Muted"
        ))
        layout.addSpacing(6)

        # --- Apparence ---
        theme_card, theme_body = make_card("Apparence")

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
                lambda checked=False, k=key: self.theme_selected.emit(k)
            )

            self.theme_buttons[key] = button
            theme_row.addWidget(button)

        theme_body.addWidget(theme_label)
        theme_body.addLayout(theme_row)

        layout.addWidget(theme_card)

        # --- Police ---
        font_card, font_body = make_card("Police de traduction")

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
        perf_card, perf_body = make_card("Performance")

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
        self.cache_clear_button.clicked.connect(self.confirm_clear_cache)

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
        providers_card, providers_body = make_card("Fournisseurs IA")

        self.providers_panel = ProvidersPanel()
        providers_body.addWidget(self.providers_panel)

        layout.addWidget(providers_card)

        # --- Journal ---
        log_card, log_body = make_card("Journal des erreurs")
        log_body.addWidget(make_label(str(LOG_FILE), "Muted"))
        log_body.addWidget(make_button("Ouvrir le journal", self.open_log))
        layout.addWidget(log_card)

        layout.addStretch()

    def open_log(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG_FILE)))

    def show_theme(self, name):
        for key, button in self.theme_buttons.items():
            button.setChecked(key == name)
            button.setStyleSheet(swatch_stylesheet(key, key == name))

    def show_cache_count(self, count):
        self.cache_info_label.setText(
            f"{count} traduction(s) en cache. Un texte déjà traduit (mêmes "
            "langues, même fournisseur) n'est pas redemandé à l'IA lors "
            "d'une relance."
        )

    def change_quality(self, index):
        self.quality = self.quality_combo.itemData(index)
        self.settings.setValue("quality", self.quality)
        self.quality_changed.emit(self.quality)

    def change_cache_enabled(self, index):
        self.cache_enabled = bool(self.cache_combo.itemData(index))
        self.settings.setValue("translation_cache", self.cache_enabled)
        self.cache_changed.emit(self.cache_enabled)

    def confirm_clear_cache(self):
        answer = QMessageBox.question(
            self, "Vider le cache",
            "Supprimer toutes les traductions gardées en cache ?\n\n"
            "Les prochains textes seront de nouveau demandés à l'IA."
        )

        if answer == QMessageBox.StandardButton.Yes:
            self.cache_clear_requested.emit()

    def select_font(self):
        start = str(Path(self.font_path).parent) if self.font_path else ""
        path, _ = QFileDialog.getOpenFileName(
            self, "Choisir une police", start,
            "Fichiers de police (*.ttf *.otf)"
        )

        if not path:
            return

        self.font_path = path
        self.settings.setValue("font_path", path)
        self.font_label.setText(f"Police actuelle : {Path(path).name}")
        self.font_changed.emit(path)

    def change_font_size(self, size):
        self.font_size = size
        self.font_size_label.setText(f"Taille actuelle : {size} px")
        self.settings.setValue("font_size", size)
        self.font_size_changed.emit(size)

    def change_font_size_mode(self, index):
        mode = self.font_size_mode_combo.itemData(index)
        self.font_size_mode = mode
        self.settings.setValue("font_size_mode", mode)
        self.font_size_slider.setEnabled(mode == "manual")
        self.font_mode_changed.emit(mode)
