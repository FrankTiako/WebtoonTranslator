"""Briques d'interface communes aux panneaux."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QVBoxLayout
)


def make_card(title, step=None, accent=False):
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


def make_label(text, name="FieldLabel"):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


def make_button(text, on_click=None, name=None, tip=None):
    button = QPushButton(text)
    button.setCursor(Qt.CursorShape.PointingHandCursor)

    if name:
        button.setObjectName(name)
    if tip:
        button.setToolTip(tip)
    if on_click:
        button.clicked.connect(lambda checked=False: on_click())

    return button


def make_segments(parent, entries, current, on_change):
    """Boutons segmentés (un seul actif). entries = [(texte, valeur)]."""
    row = QHBoxLayout()
    row.setSpacing(0)

    group = QButtonGroup(parent)
    group.setExclusive(True)

    for position, (text, value) in enumerate(entries):
        button = make_button(text, name="Segment")
        button.setCheckable(True)

        if position == 0:
            button.setProperty("position", "first")
        elif position == len(entries) - 1:
            button.setProperty("position", "last")

        button.setProperty("value", value)
        button.setChecked(value == current)
        button.clicked.connect(lambda checked=False, v=value: on_change(v))

        group.addButton(button)
        row.addWidget(button)

    return row, group


def scrollable(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(widget)
    return area


def setting_bool(settings, key, default):
    return str(settings.value(key, default)).lower() in ("true", "1")
