"""Correction manuelle des bulles d'une page déjà traduite."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget,
    QMessageBox, QPlainTextEdit, QScrollArea, QSpinBox, QVBoxLayout
)

from cleaning.mask_generator import MaskGenerator
from core import edit_project
from core.app_logging import log
from documents.exporter import export_document
from gui.widgets import make_button, make_label
from typesetting.text_renderer import TextRenderer

VIEW_WIDTH = 620


class PageView(QLabel):
    """Page affichée ; un clic choisit la bulle située dessous."""

    def __init__(self, on_click):
        super().__init__()
        self.on_click = on_click

    def mousePressEvent(self, event):
        self.on_click(event.position().x(), event.position().y())


class BubbleEditorDialog(QDialog):

    def __init__(self, project_dir, font_path, font_size, font_size_mode,
                 image_quality, dpi=96, jpeg_quality=90, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Corriger des bulles")
        self.resize(1100, 800)

        self.project_dir = Path(project_dir)
        self.pages = edit_project.list_pages(self.project_dir)
        self.renderer = TextRenderer(font_path, font_size, font_size_mode)
        self.mask_generator = MaskGenerator()
        self.image_quality = image_quality
        self.dpi = dpi
        self.jpeg_quality = jpeg_quality
        self.data = None
        self.scale = 1.0

        layout = QHBoxLayout(self)

        self.view = PageView(self._click)
        self.view.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.view)
        self.scroll.setMinimumWidth(VIEW_WIDTH + 30)
        layout.addWidget(self.scroll)

        side = QVBoxLayout()
        self.page_combo = QComboBox()
        self.page_combo.addItems([page.stem for page in self.pages])
        self.bubble_list = QListWidget()
        self.original_label = make_label("", "Muted")
        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText(
            "Vide = garder le texte d'origine dans l'image"
        )
        self.size_box = QSpinBox()
        self.size_box.setRange(0, 120)
        self.size_box.setSpecialValueText("Taille : automatique")
        self.size_box.setPrefix("Taille : ")

        for widget in (
            make_label("PAGE"), self.page_combo, make_label("BULLES"),
            self.bubble_list, self.original_label, self.text_edit,
            self.size_box, make_button("Appliquer à la page", self.apply)
        ):
            side.addWidget(widget)

        info = edit_project.load_project_info(self.project_dir)

        if info and info["output_format"] != "images":
            side.addWidget(make_button(
                f"Recréer le {info['output_format'].upper()}", self.export
            ))

        layout.addLayout(side, 1)

        self.page_combo.currentIndexChanged.connect(self.load_page)
        self.bubble_list.currentRowChanged.connect(self.show_bubble)
        self.load_page(0)

    def load_page(self, index):
        if not 0 <= index < len(self.pages):
            return

        self.data = edit_project.load_page(self.pages[index])
        self.bubble_list.clear()

        for group in self.data["groups"]:
            self.bubble_list.addItem(self._title(group))

        self.bubble_list.setCurrentRow(0)
        self._draw()

    def _title(self, group):
        text = self.data["translations"].get(
            str(group["gid"]), "(non traduit)"
        )
        return f"{group['gid']}. {text}"

    def _group(self):
        row = self.bubble_list.currentRow()

        if self.data is None or not 0 <= row < len(self.data["groups"]):
            return None

        return self.data["groups"][row]

    def show_bubble(self, row):
        group = self._group()

        if group is None:
            self.original_label.setText("")
            self.text_edit.clear()
            return

        key = str(group["gid"])
        self.original_label.setText(f"Original : {group['text']}")
        self.text_edit.setPlainText(self.data["translations"].get(key, ""))
        self.size_box.setValue(self.data["sizes"].get(key, 0))
        self._draw()

    def _draw(self):
        if self.data is None:
            return

        _, translated = edit_project.page_paths(
            self.data, self.pages[self.page_combo.currentIndex()]
        )
        pixmap = QPixmap(str(translated))

        if pixmap.isNull():
            self.view.setText(f"Image introuvable : {translated}")
            self.view.adjustSize()
            return

        scaled = pixmap.scaledToWidth(
            min(VIEW_WIDTH, pixmap.width()),
            Qt.TransformationMode.SmoothTransformation
        )
        self.scale = scaled.width() / pixmap.width()
        group = self._group()

        if group:
            b = group["bounds"]
            painter = QPainter(scaled)
            painter.setPen(QPen(QColor(230, 40, 90), 3))
            painter.drawRect(
                int(b["x_min"] * self.scale), int(b["y_min"] * self.scale),
                int((b["x_max"] - b["x_min"]) * self.scale),
                int((b["y_max"] - b["y_min"]) * self.scale)
            )
            painter.end()

        self.view.setPixmap(scaled)
        self.view.resize(scaled.size())

        if group:
            self.scroll.ensureVisible(
                0, int(group["bounds"]["y_min"] * self.scale), 0, 200
            )

    def _click(self, x, y):
        if self.data is None:
            return

        x, y = x / self.scale, y / self.scale

        for row, group in enumerate(self.data["groups"]):
            b = group["bounds"]

            if (b["x_min"] <= x <= b["x_max"]
                    and b["y_min"] <= y <= b["y_max"]):
                self.bubble_list.setCurrentRow(row)
                return

    def _busy(self, action):
        """Exécute une action locale avec le sablier ; signale les erreurs."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        try:
            return action(), None
        except Exception as error:
            log.error("Correction impossible", exc_info=True)
            return None, error
        finally:
            QApplication.restoreOverrideCursor()

    def apply(self):
        group = self._group()

        if group is None:
            return

        edit_project.set_bubble(
            self.data, group["gid"],
            self.text_edit.toPlainText(), self.size_box.value()
        )
        page = self.pages[self.page_combo.currentIndex()]

        _, error = self._busy(lambda: edit_project.render_saved_page(
            page, self.data, self.mask_generator, self.renderer,
            self.image_quality
        ))

        if error:
            QMessageBox.critical(self, "Erreur", str(error))
            return

        self.bubble_list.currentItem().setText(self._title(group))
        self._draw()

        if self.renderer.last_skipped:
            QMessageBox.warning(
                self, "Texte trop long",
                "Ce texte ne tient pas dans sa zone (raccourcissez-le ou "
                "réduisez la taille) :\n\n"
                + "\n".join(self.renderer.last_skipped)
            )

    def export(self):
        def build():
            info = edit_project.load_project_info(self.project_dir)
            return export_document(
                info["final_images"], info["output_base"],
                info["output_format"], title=info["title"],
                language=info["language"], dpi=self.dpi,
                jpeg_quality=self.jpeg_quality
            )

        path, error = self._busy(build)

        if error:
            QMessageBox.critical(self, "Erreur", str(error))
        else:
            QMessageBox.information(self, "Fichier recréé", str(path))
