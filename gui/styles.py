
DARK_THEME = """
QMainWindow {
    background-color: #111318;
}

QWidget {
    color: #E8EAF0;
    font-family: "Segoe UI";
    font-size: 10pt;
}

QFrame#Sidebar {
    background-color: #191C24;
    border-right: 1px solid #292D38;
}

QLabel#AppTitle {
    font-size: 20pt;
    font-weight: bold;
    color: #FFFFFF;
}

QLabel#SectionTitle {
    font-size: 15pt;
    font-weight: bold;
    color: #FFFFFF;
}

QPushButton {
    background-color: #252A36;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 10px 16px;
}

QPushButton:hover {
    background-color: #343B4B;
}

QPushButton#PrimaryButton {
    background-color: #6658E8;
    font-weight: bold;
}

QPushButton#PrimaryButton:hover {
    background-color: #786BFA;
}

QComboBox, QLineEdit {
    background-color: #202430;
    border: 1px solid #343A49;
    border-radius: 7px;
    padding: 9px;
    color: white;
}

QProgressBar {
    background-color: #252A36;
    border: none;
    border-radius: 5px;
    height: 10px;
    text-align: center;
}

QProgressBar::chunk {
    background-color: #6658E8;
    border-radius: 5px;
}

QPushButton#NavButton {
    background-color: transparent;
    color: #A9AFBF;
    text-align: left;
}
QPushButton#NavButton:hover { background-color: #252A36; }
QPushButton#NavButton:checked {
    background-color: #2B2745;
    color: #FFFFFF;
    border-left: 3px solid #6658E8;
}
QPushButton#NavButton:disabled { color: #555B6B; }

QPushButton:disabled {
    background-color: #1B1E27;
    color: #5A6070;
}

QFrame#Card {
    background-color: #191C24;
    border: 1px solid #292D38;
    border-radius: 12px;
}

QPushButton#DangerButton {
    background-color: #C0392B;
    font-weight: bold;
}
QPushButton#DangerButton:hover { background-color: #E04B3A; }
QPushButton#DangerButton:disabled {
    background-color: #3A2724;
    color: #8A6A66;
}
"""
