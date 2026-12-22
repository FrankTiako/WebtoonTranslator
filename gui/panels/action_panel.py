"""Boutons d'action, progression et temps restant."""

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QProgressBar, QSpinBox, QVBoxLayout, QWidget
)

from core.eta import format_duration
from gui.widgets import make_button, make_label

START_TEXT = "Lancer la traduction"


class ActionPanel(QWidget):

    translate_clicked = Signal()
    preview_clicked = Signal()
    retry_clicked = Signal()
    stop_clicked = Signal()
    edit_clicked = Signal()

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        preview_row = QHBoxLayout()
        self.preview_button = make_button(
            "Aperçu d'une page", self.preview_clicked.emit,
            tip="Traduit une seule page, sans rien écrire dans la destination."
        )
        self.page_box = QSpinBox()
        self.page_box.setRange(1, 9999)
        self.page_box.setPrefix("Page ")
        preview_row.addWidget(self.preview_button, 1)
        preview_row.addWidget(self.page_box)
        layout.addLayout(preview_row)

        self.translate_button = make_button(
            START_TEXT, self.translate_clicked.emit, "PrimaryButton"
        )
        self.retry_button = make_button(
            "Relancer les pages en échec", self.retry_clicked.emit,
            tip="Retraite uniquement les pages qui ont échoué."
        )
        self.stop_button = make_button(
            "Arrêter la traduction", self._stop, "DangerButton"
        )
        self.edit_button = make_button(
            "Corriger des bulles", self.edit_clicked.emit,
            tip="Modifier le texte ou la taille d'une bulle déjà traduite."
        )
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.eta_label = make_label("", "Muted")

        for widget in (
            self.translate_button, self.retry_button, self.stop_button,
            self.progress_bar, self.eta_label, self.edit_button
        ):
            layout.addWidget(widget)

        for widget in (
            self.retry_button, self.stop_button,
            self.progress_bar, self.eta_label
        ):
            widget.setVisible(False)

        # Le décompte avance entre deux mesures (requête IA longue)
        self._remaining = -1.0
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

    def set_busy(self, text):
        self.translate_button.setText(text)
        self.translate_button.setEnabled(False)
        self.preview_button.setEnabled(False)

    def set_status(self, text):
        self.translate_button.setText(text)

    def set_idle(self):
        self.translate_button.setText(START_TEXT)
        self.translate_button.setEnabled(True)
        self.preview_button.setEnabled(True)
        self.progress_bar.setVisible(False)

    def show_progress(self, value, maximum):
        self.progress_bar.setMaximum(maximum)
        self.progress_bar.setValue(value)
        self.progress_bar.setVisible(True)

    def set_failures(self, count):
        self.retry_button.setVisible(count > 0)

        if count > 0:
            self.retry_button.setText(f"Relancer les {count} page(s) en échec")

    def task_started(self):
        self.retry_button.setEnabled(False)
        self.edit_button.setEnabled(False)
        self.stop_button.setText("Arrêter la traduction")
        self.stop_button.setEnabled(True)
        self.stop_button.setVisible(True)
        self.set_eta(-1)
        self.eta_label.setVisible(True)
        self._timer.start()

    def task_ended(self):
        self._timer.stop()
        self.eta_label.setVisible(False)
        self.stop_button.setVisible(False)
        self.retry_button.setEnabled(True)
        self.edit_button.setEnabled(True)

    def set_eta(self, seconds):
        self._remaining = seconds
        self._show_eta()

    def _tick(self):
        if self._remaining > 0:
            self._remaining = max(0.0, self._remaining - 1)
            self._show_eta()

    def _show_eta(self):
        self.eta_label.setText(
            "Temps restant : calcul..." if self._remaining < 0
            else f"Temps restant estimé : {format_duration(self._remaining)}"
        )

    def _stop(self):
        self.stop_button.setEnabled(False)
        self.stop_button.setText("Arrêt en cours...")
        self.translate_button.setText("Arrêt en cours...")
        self.stop_clicked.emit()
