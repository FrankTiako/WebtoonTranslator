"""Barre latérale de navigation."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget
)

from gui.widgets import make_button, make_label, setting_bool


class Sidebar(QFrame):

    page_requested = Signal(int)
    collapsed_changed = Signal()

    def __init__(self, settings):
        super().__init__()
        self.setObjectName("Sidebar")
        self.settings = settings

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 22, 14, 14)
        layout.setSpacing(8)

        brand = QHBoxLayout()
        brand.setSpacing(12)

        logo = QLabel("訳")
        logo.setObjectName("Logo")
        logo.setFixedSize(46, 46)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.titles = QWidget()
        titles = QVBoxLayout(self.titles)
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(0)
        titles.addWidget(make_label("WEBTOON", "AppTitle"))
        titles.addWidget(make_label("TRANSLATOR", "AppTitleAccent"))

        brand.addWidget(logo)
        brand.addWidget(self.titles)
        brand.addStretch()
        layout.addLayout(brand)
        layout.addSpacing(6)

        bar = QFrame()
        bar.setObjectName("AccentBar")
        bar.setFixedHeight(6)
        layout.addWidget(bar)
        layout.addSpacing(18)

        # (symbole, texte, index de page ou None si la page n'existe pas)
        items = [
            ("⌂", "Tableau de bord", 0),
            ("✎", "Traduction", None),
            ("⟲", "Historique", None),
            ("⚙", "Paramètres", 1),
        ]

        self.nav_group = QButtonGroup(self)
        self.nav_buttons = []

        for glyph, name, page in items:
            button = make_button("", name="NavButton")
            button.setCheckable(True)

            if page is None:
                button.setEnabled(False)
            else:
                button.clicked.connect(
                    lambda checked=False, p=page: self.page_requested.emit(p)
                )

            self.nav_group.addButton(button)
            layout.addWidget(button)
            self.nav_buttons.append((button, glyph, name))

        self.nav_buttons[0][0].setChecked(True)
        layout.addStretch()

        self.version_label = make_label("Version 1.0.0", "Muted")
        layout.addWidget(self.version_label)

        self.collapse_button = make_button(
            "", lambda: self.set_collapsed(not self.collapsed),
            name="IconButton"
        )
        layout.addWidget(self.collapse_button)

        self.set_collapsed(
            setting_bool(settings, "sidebar_collapsed", False), save=False
        )

    def set_collapsed(self, collapsed, save=True):
        self.collapsed = bool(collapsed)

        self.setFixedWidth(82 if collapsed else 244)
        self.titles.setVisible(not collapsed)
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
            self.settings.setValue("sidebar_collapsed", self.collapsed)

        self.collapsed_changed.emit()
