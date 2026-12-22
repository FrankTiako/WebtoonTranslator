"""Panneau de sortie : destination, formats, correction."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QSlider, QVBoxLayout, QWidget
)

from core.image_io import DEFAULT_IMAGE_QUALITY, SUFFIXES
from gui.widgets import (
    make_button, make_card, make_label, make_segments, setting_bool
)


class OutputPanel(QWidget):

    # format d'image, qualité ou correction modifiés
    options_changed = Signal()

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.output_path = None

        self.output_format = settings.value("output_format", "images")
        self.image_format = settings.value("image_format", "png")

        if self.image_format not in SUFFIXES:
            self.image_format = "png"

        self.image_quality = int(
            settings.value("image_quality", DEFAULT_IMAGE_QUALITY)
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        card, body = make_card("Sortie", step=3)

        body.addWidget(make_button(
            "Choisir le dossier de destination", self.select_folder
        ))
        self.folder_label = make_label(
            "Aucun dossier de destination sélectionné", "Selection"
        )
        body.addWidget(self.folder_label)

        body.addWidget(make_label("FORMAT DE SORTIE"))
        row, self.format_group = make_segments(
            self,
            [("Images", "images"), ("CBZ", "cbz"), ("PDF", "pdf")],
            self.output_format,
            self.set_output_format
        )
        body.addLayout(row)

        body.addWidget(make_label("FORMAT DES PAGES"))
        row, self.image_group = make_segments(
            self,
            [("PNG", "png"), ("JPEG", "jpg"), ("WebP", "webp")],
            self.image_format,
            self.set_image_format
        )
        body.addLayout(row)

        self.quality_label = make_label("", "Muted")
        self.quality_slider = QSlider(Qt.Orientation.Horizontal)
        self.quality_slider.setRange(50, 100)
        self.quality_slider.setValue(self.image_quality)
        self.quality_slider.valueChanged.connect(self.set_image_quality)
        body.addWidget(self.quality_label)
        body.addWidget(self.quality_slider)

        self.keep_edit_box = QCheckBox("Permettre de corriger les bulles après")
        self.keep_edit_box.setToolTip(
            "Garde un dossier _edition dans la destination (avec les pages "
            "d'origine pour un PDF / CBZ)."
        )
        self.keep_edit_box.setChecked(
            setting_bool(settings, "keep_edit", True)
        )
        self.keep_edit_box.toggled.connect(self.set_keep_edit)
        body.addWidget(self.keep_edit_box)

        layout.addWidget(card)
        self._refresh_quality()

    @property
    def keep_edit(self):
        return self.keep_edit_box.isChecked()

    def _refresh_quality(self):
        lossy = self.image_format != "png"
        self.quality_slider.setVisible(lossy)

        if not lossy:
            text = "Sans perte, fichiers lourds."
        else:
            text = f"Qualité : {self.image_quality}"

            if self.image_format == "webp":
                text += (
                    "  (pages de plus de 16 383 px et PDF : JPEG à la place)"
                )

        self.quality_label.setText(text)

    def set_output_format(self, value):
        self.output_format = value
        self.settings.setValue("output_format", value)

    def set_image_format(self, value):
        self.image_format = value
        self.settings.setValue("image_format", value)
        self._refresh_quality()
        self.options_changed.emit()

    def set_image_quality(self, value):
        self.image_quality = value
        self.settings.setValue("image_quality", value)
        self._refresh_quality()
        self.options_changed.emit()

    def set_keep_edit(self, value):
        self.settings.setValue("keep_edit", value)
        self.options_changed.emit()

    def select_folder(self):
        path = QFileDialog.getExistingDirectory(
            self, "Choisir le dossier de destination", "",
            QFileDialog.Option.ShowDirsOnly
        )

        if path:
            self.output_path = path
            self.folder_label.setText(f"Destination : {path}")
