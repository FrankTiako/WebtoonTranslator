"""Aperçu : original, traduit, ou les deux côte à côte."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget, QFrame
)

from gui.widgets import make_card, make_label, make_segments


class PreviewPanel(QWidget):

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.original = None
        self.translated = None
        self.mode = settings.value("preview_mode", "compare")

        # Redimensionne les aperçus avec un léger délai (fluidité)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.refresh)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        card, body = make_card("Aperçu", accent=True)
        card.setMinimumHeight(560)

        row, self.group = make_segments(
            self,
            [("Original", "original"), ("Traduit", "translated"),
             ("Comparer", "compare")],
            self.mode,
            self.set_mode
        )
        body.itemAt(0).layout().addLayout(row)

        inner = QWidget()
        inner_layout = QHBoxLayout(inner)
        inner_layout.setContentsMargins(0, 0, 0, 0)
        inner_layout.setSpacing(14)
        inner_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.original_label, self.original_column = self._column("ORIGINAL")
        self.translated_label, self.translated_column = self._column("TRADUIT")
        inner_layout.addWidget(self.original_column)
        inner_layout.addWidget(self.translated_column)
        inner_layout.addStretch()

        self.scroll = QScrollArea()
        self.scroll.setObjectName("PreviewScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidget(inner)
        body.addWidget(self.scroll, 1)
        layout.addWidget(card)

        self.set_mode(self.mode, save=False)

    def _column(self, caption):
        label = QLabel()
        label.setObjectName("Preview")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(make_label(caption, "PreviewCaption"))
        layout.addWidget(label)
        layout.addStretch()

        return label, column

    def set_mode(self, mode, save=True):
        if mode not in ("original", "translated", "compare"):
            mode = "compare"

        self.mode = mode
        self.original_column.setVisible(mode in ("original", "compare"))
        self.translated_column.setVisible(mode in ("translated", "compare"))

        for button in self.group.buttons():
            button.setChecked(button.property("value") == mode)

        if save:
            self.settings.setValue("preview_mode", mode)

        self.refresh()

    def show_original(self, pixmap):
        self.original = pixmap
        self.translated = None

        if self.mode == "translated":
            self.set_mode("compare")
        else:
            self.refresh()

    def show_translated(self, image_path):
        pixmap = QPixmap(str(image_path))

        if pixmap.isNull():
            return

        self.translated = pixmap

        if self.mode == "original":
            self.set_mode("compare")
        else:
            self.refresh()

    def show_pair(self, original_path, translated_path):
        self.original = QPixmap(str(original_path))
        self.translated = QPixmap(str(translated_path))
        self.set_mode("compare")

    def _width(self):
        available = max(220, self.scroll.viewport().width() - 6)

        if self.mode == "compare":
            return max(180, (available - 14) // 2 - 4)

        return min(available, 620)

    def _show(self, label, pixmap, width, placeholder):
        if pixmap is None or pixmap.isNull():
            label.setPixmap(QPixmap())
            label.setText(placeholder)
            label.setFixedSize(width, min(380, int(width * 1.3)))
            return

        scaled = pixmap.scaledToWidth(
            max(1, width - 4), Qt.TransformationMode.SmoothTransformation
        )
        label.setText("")
        label.setPixmap(scaled)
        label.setFixedSize(width, scaled.height() + 4)

    def refresh(self):
        width = self._width()
        self._show(self.original_label, self.original, width,
                   "Aucune image sélectionnée")
        self._show(self.translated_label, self.translated, width,
                   "Le résultat apparaîtra ici")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()
