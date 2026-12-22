"""Panneau d'entrée : ce qu'on traduit, et dans quelles langues."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QMessageBox,
    QVBoxLayout, QWidget
)
from PySide6.QtGui import QPixmap

from documents.listing import natural_sort_key
from gui.widgets import make_button, make_card, make_label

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


class InputPanel(QWidget):

    # image choisie (pour l'afficher dans l'aperçu)
    image_selected = Signal(object)

    def __init__(self):
        super().__init__()

        # kind : None, "image", "folder", "batch" ou "document"
        self.kind = None
        self.paths = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        self._build_import(layout)
        self._build_languages(layout)

    def _build_import(self, layout):
        card, body = make_card("Importer", step=1)
        grid = QGridLayout()
        grid.setSpacing(10)

        entries = [
            ("Image", self.import_image, "Traduire une seule image"),
            ("Chapitre", self.import_chapter,
             "Traduire toutes les images d'un dossier"),
            ("Plusieurs chapitres", self.import_batch,
             "Traduire un dossier contenant plusieurs chapitres"),
            ("PDF / CBZ", self.import_document,
             "Importer un ou plusieurs fichiers PDF / CBZ"),
        ]

        for index, (text, handler, tip) in enumerate(entries):
            button = make_button(text, handler, "ImportButton", tip)
            grid.addWidget(button, index // 2, index % 2)

        body.addLayout(grid)
        self.selection_label = make_label("Aucune sélection", "Selection")
        body.addWidget(self.selection_label)
        layout.addWidget(card)

    def _build_languages(self, layout):
        card, body = make_card("Langues", step=2)
        row = QHBoxLayout()
        row.setSpacing(10)

        self.source_language = QComboBox()
        self.target_language = QComboBox()
        columns = []

        for combo, title, default in (
            (self.source_language, "LANGUE SOURCE", "English"),
            (self.target_language, "LANGUE CIBLE", "German"),
        ):
            for label, value in LANGUAGES:
                combo.addItem(label, value)

            combo.setCurrentIndex(combo.findData(default))

            column = QVBoxLayout()
            column.setSpacing(4)
            column.addWidget(make_label(title))
            column.addWidget(combo)
            columns.append(column)

        swap = make_button(
            "⇄", self.swap_languages, "SwapButton", "Inverser les langues"
        )
        swap.setFixedSize(34, 34)

        row.addLayout(columns[0], 1)
        row.addWidget(swap, alignment=Qt.AlignmentFlag.AlignBottom)
        row.addLayout(columns[1], 1)
        body.addLayout(row)
        layout.addWidget(card)

    def languages(self):
        return (
            self.source_language.currentData(),
            self.target_language.currentData()
        )

    def swap_languages(self):
        source, target = self.languages()
        self.source_language.setCurrentIndex(
            self.source_language.findData(target)
        )
        self.target_language.setCurrentIndex(
            self.target_language.findData(source)
        )

    def _select(self, kind, paths, text):
        self.kind = kind
        self.paths = list(paths)
        self.selection_label.setText(text)

    def import_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Sélectionner une image", "",
            "Images (*.png *.jpg *.jpeg *.webp)"
        )

        if not path:
            return

        pixmap = QPixmap(path)

        if pixmap.isNull():
            QMessageBox.warning(
                self, "Erreur", "Impossible de charger cette image."
            )
            return

        self._select("image", [path], f"Image : {path}")
        self.image_selected.emit(pixmap)

    def import_chapter(self):
        path = QFileDialog.getExistingDirectory(
            self, "Sélectionner le dossier du chapitre"
        )

        if path:
            self._select("folder", [path], f"Chapitre : {path}")

    def import_batch(self):
        path = QFileDialog.getExistingDirectory(
            self, "Sélectionner le dossier contenant les chapitres"
        )

        if path:
            self._select("batch", [path], f"Lot de chapitres : {path}")

    def import_document(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Sélectionner un ou plusieurs PDF / CBZ", "",
            "Documents (*.pdf *.cbz *.zip)"
        )

        if not paths:
            return

        paths.sort(key=natural_sort_key)

        if len(paths) == 1:
            text = f"Document : {paths[0]}"
        else:
            names = ", ".join(Path(path).name for path in paths[:3])

            if len(paths) > 3:
                names += f"... (+{len(paths) - 3})"

            text = f"{len(paths)} documents, dans cet ordre : {names}"

        self._select("document", paths, text)
