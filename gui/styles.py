"""Thèmes de l'application : Noir, Blanc et Jaune.

Chaque thème est un simple dictionnaire de couleurs. La feuille de style
Qt est générée à partir de ce dictionnaire : pour créer un nouveau thème,
il suffit d'ajouter une entrée dans THEMES.

    build_stylesheet("noir")  ->  texte QSS à passer à setStyleSheet()
"""

from string import Template


# ----------------------------------------------------------------------
# Palettes
# ----------------------------------------------------------------------

THEMES = {

    # Fond noir, accent jaune
    "noir": {
        "label": "Noir",
        "bg": "#0A0A0A",
        "surface": "#151515",
        "surface2": "#1F1F1F",
        "input": "#101010",
        "border": "#2C2C2C",
        "strong": "#FFD400",          # bordures marquées
        "text": "#F4F4EF",
        "muted": "#8E8E86",
        "accent": "#FFD400",
        "accent_hover": "#FFE24D",
        "on_accent": "#0A0A0A",
        "danger": "#FF5A4D",
        "danger_hover": "#FF7A6E",
        "ok": "#7BE495",
        "select": "#2A2400",
    },

    # Fond blanc cassé, contours noirs, accent jaune
    "blanc": {
        "label": "Blanc",
        "bg": "#F6F5EF",
        "surface": "#FFFFFF",
        "surface2": "#EFEDE3",
        "input": "#FFFFFF",
        "border": "#CFCCBF",
        "strong": "#111111",
        "text": "#111111",
        "muted": "#6D6B62",
        "accent": "#FFD400",
        "accent_hover": "#FFE24D",
        "on_accent": "#111111",
        "danger": "#D93025",
        "danger_hover": "#E8574D",
        "ok": "#1B8A3A",
        "select": "#FFF3B0",
    },

    # Fond jaune, éléments noirs
    "jaune": {
        "label": "Jaune",
        "bg": "#FFD400",
        "surface": "#FFE45C",
        "surface2": "#FFEE94",
        "input": "#FFF6C2",
        "border": "#B89B00",
        "strong": "#111111",
        "text": "#111111",
        "muted": "#5A4D00",
        "accent": "#111111",
        "accent_hover": "#333333",
        "on_accent": "#FFD400",
        "danger": "#B3261E",
        "danger_hover": "#D0453C",
        "ok": "#14612B",
        "select": "#FFF6C2",
    },
}

DEFAULT_THEME = "noir"


_TEMPLATE = Template("""
/* ---------- Base ---------- */

QMainWindow, QStackedWidget {
    background-color: $bg;
}

QWidget {
    color: $text;
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 10pt;
}

QLabel {
    background: transparent;
}

QScrollArea, QScrollArea > QWidget > QWidget {
    background-color: $bg;
    border: none;
}

QScrollArea#PreviewScroll, QScrollArea#PreviewScroll > QWidget > QWidget {
    background-color: transparent;
}

QToolTip {
    background-color: $text;
    color: $bg;
    border: none;
    padding: 5px 8px;
}

/* ---------- Barre latérale ---------- */

QFrame#Sidebar {
    background-color: $surface;
    border-right: 2px solid $strong;
}

QFrame#AccentBar {
    background-color: $accent;
    border: none;
    border-radius: 3px;
}

QLabel#Logo {
    background-color: $accent;
    color: $on_accent;
    border-radius: 10px;
    font-size: 17pt;
    font-weight: 900;
}

QLabel#AppTitle {
    font-family: "Bahnschrift", "Segoe UI Black", "Segoe UI", sans-serif;
    font-size: 15pt;
    font-weight: 900;
    color: $text;
}

QLabel#AppTitleAccent {
    font-family: "Bahnschrift", "Segoe UI Black", "Segoe UI", sans-serif;
    font-size: 15pt;
    font-weight: 900;
    color: $accent;
}

QLabel#Muted {
    color: $muted;
}

QPushButton#NavButton {
    background-color: transparent;
    color: $muted;
    border: 2px solid transparent;
    border-radius: 8px;
    padding: 11px 14px;
    text-align: left;
    font-weight: 600;
}
QPushButton#NavButton:hover {
    background-color: $surface2;
    color: $text;
}
QPushButton#NavButton:checked {
    background-color: $accent;
    color: $on_accent;
    font-weight: 800;
}
QPushButton#NavButton:disabled {
    color: $border;
}

QPushButton#IconButton {
    background-color: transparent;
    color: $muted;
    border: 2px solid transparent;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12pt;
}
QPushButton#IconButton:hover {
    background-color: $surface2;
    color: $text;
}

/* ---------- Titres ---------- */

QLabel#SectionTitle {
    font-family: "Bahnschrift", "Segoe UI Black", "Segoe UI", sans-serif;
    font-size: 22pt;
    font-weight: 900;
    color: $text;
}

QLabel#CardTitle {
    font-family: "Bahnschrift", "Segoe UI Black", "Segoe UI", sans-serif;
    font-size: 11pt;
    font-weight: 800;
    color: $text;
}

QLabel#StepBadge {
    background-color: $accent;
    color: $on_accent;
    border-radius: 13px;
    font-weight: 900;
}

QLabel#Chip {
    background-color: $accent;
    color: $on_accent;
    border-radius: 11px;
    padding: 4px 12px;
    font-weight: 800;
    font-size: 9pt;
}

QLabel#FieldLabel {
    color: $muted;
    font-size: 9pt;
    font-weight: 700;
}

QLabel#Selection {
    background-color: $surface2;
    border: 1px dashed $border;
    border-radius: 8px;
    padding: 9px 11px;
    color: $muted;
}

/* ---------- Cartes ---------- */

QFrame#Card {
    background-color: $surface;
    border: 2px solid $border;
    border-radius: 14px;
}

QFrame#CardAccent {
    background-color: $surface;
    border: 2px solid $strong;
    border-radius: 14px;
}

/* ---------- Boutons ---------- */

QPushButton {
    background-color: $surface2;
    color: $text;
    border: 2px solid $border;
    border-radius: 9px;
    padding: 9px 14px;
    font-weight: 600;
}
QPushButton:hover {
    border-color: $strong;
}
QPushButton:pressed {
    background-color: $border;
}
QPushButton:disabled {
    background-color: $surface;
    color: $muted;
    border-color: $border;
}

QPushButton#PrimaryButton {
    background-color: $accent;
    color: $on_accent;
    border: 2px solid $strong;
    padding: 14px 18px;
    font-size: 11pt;
    font-weight: 900;
}
QPushButton#PrimaryButton:hover {
    background-color: $accent_hover;
}
QPushButton#PrimaryButton:disabled {
    background-color: $surface2;
    color: $muted;
    border-color: $border;
}

QPushButton#DangerButton {
    background-color: $danger;
    color: #FFFFFF;
    border: 2px solid $danger;
    font-weight: 800;
}
QPushButton#DangerButton:hover {
    background-color: $danger_hover;
    border-color: $danger_hover;
}
QPushButton#DangerButton:disabled {
    background-color: $surface2;
    color: $muted;
    border-color: $border;
}

QPushButton#ImportButton {
    background-color: $surface2;
    border: 2px solid $border;
    border-radius: 10px;
    padding: 14px 8px;
    font-weight: 700;
}
QPushButton#ImportButton:hover {
    background-color: $select;
    border-color: $strong;
}

QPushButton#Segment {
    background-color: $surface2;
    color: $muted;
    border: 2px solid $border;
    border-radius: 0px;
    padding: 8px 16px;
    font-weight: 700;
}
QPushButton#Segment:hover {
    color: $text;
    border-color: $strong;
}
QPushButton#Segment:checked {
    background-color: $text;
    color: $bg;
    border-color: $text;
}
QPushButton#Segment[position="first"] {
    border-top-left-radius: 9px;
    border-bottom-left-radius: 9px;
}
QPushButton#Segment[position="last"] {
    border-top-right-radius: 9px;
    border-bottom-right-radius: 9px;
}

QPushButton#SwapButton {
    background-color: $surface2;
    border: 2px solid $border;
    border-radius: 17px;
    padding: 0px;
    font-size: 12pt;
    font-weight: 900;
}
QPushButton#SwapButton:hover {
    background-color: $accent;
    color: $on_accent;
    border-color: $strong;
}

/* ---------- Champs ---------- */

QComboBox, QLineEdit, QPlainTextEdit {
    background-color: $input;
    border: 2px solid $border;
    border-radius: 9px;
    padding: 8px 10px;
    color: $text;
    selection-background-color: $accent;
    selection-color: $on_accent;
}
QComboBox:hover, QLineEdit:hover {
    border-color: $muted;
}
QComboBox:focus, QLineEdit:focus {
    border-color: $strong;
}
QComboBox::drop-down {
    border: none;
    width: 26px;
}
QComboBox QAbstractItemView {
    background-color: $surface;
    color: $text;
    border: 2px solid $strong;
    selection-background-color: $accent;
    selection-color: $on_accent;
    outline: none;
}

QCheckBox {
    color: $text;
    spacing: 8px;
}

QListWidget {
    background-color: $input;
    border: 2px solid $border;
    border-radius: 9px;
    padding: 4px;
}
QListWidget::item {
    padding: 8px;
    border-radius: 6px;
}
QListWidget::item:selected {
    background-color: $accent;
    color: $on_accent;
}

/* ---------- Curseur et progression ---------- */

QSlider::groove:horizontal {
    height: 6px;
    background: $border;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: $accent;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: $text;
    border: 3px solid $accent;
    width: 14px;
    margin: -8px 0;
    border-radius: 10px;
}
QSlider::handle:horizontal:disabled {
    background: $border;
    border-color: $border;
}
QSlider::sub-page:horizontal:disabled {
    background: $border;
}

QProgressBar {
    background-color: $surface2;
    border: 2px solid $border;
    border-radius: 8px;
    min-height: 14px;
    max-height: 14px;
}
QProgressBar::chunk {
    background-color: $accent;
    border-radius: 5px;
}

/* ---------- Aperçu ---------- */

QLabel#Preview {
    background-color: $surface2;
    border: 2px dashed $border;
    border-radius: 10px;
    color: $muted;
}

QLabel#PreviewCaption {
    color: $muted;
    font-size: 9pt;
    font-weight: 800;
}

/* ---------- Messages d'état ---------- */

QLabel#Status {
    color: $muted;
}
QLabel#Status[state="error"] {
    color: $danger;
    font-weight: 600;
}
QLabel#Status[state="ok"] {
    color: $ok;
    font-weight: 600;
}

/* ---------- Barres de défilement ---------- */

QScrollBar:vertical {
    background: transparent;
    width: 12px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: $border;
    border-radius: 4px;
    min-height: 36px;
}
QScrollBar::handle:vertical:hover {
    background: $muted;
}
QScrollBar:horizontal {
    background: transparent;
    height: 12px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: $border;
    border-radius: 4px;
    min-width: 36px;
}
QScrollBar::handle:horizontal:hover {
    background: $muted;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0px;
    height: 0px;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background: transparent;
}

/* ---------- Boîtes de dialogue ---------- */

QMessageBox, QDialog {
    background-color: $bg;
}
""")


def theme_names():
    """Noms internes des thèmes, dans l'ordre d'affichage."""

    return list(THEMES.keys())


def build_stylesheet(name=DEFAULT_THEME):
    """Retourne la feuille de style Qt du thème demandé."""

    colors = THEMES.get(name) or THEMES[DEFAULT_THEME]

    return _TEMPLATE.substitute(colors)


def swatch_stylesheet(name, checked):
    """Style d'un bouton d'aperçu de thème (page Paramètres)."""

    colors = THEMES[name]

    border = colors["text"] if checked else "transparent"

    return (
        f"QPushButton {{ background-color: {colors['bg']};"
        f" color: {colors['text']};"
        f" border: 3px solid {border};"
        f" border-bottom: 8px solid {colors['accent']};"
        f" border-radius: 10px; padding: 16px 10px;"
        f" font-weight: 800; }}"
    )


# Conservé pour compatibilité avec l'ancien code
DARK_THEME = build_stylesheet("noir")
