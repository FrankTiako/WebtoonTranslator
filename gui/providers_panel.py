"""Panneau Paramètres > Fournisseurs IA.

Permet d'ajouter, tester et supprimer autant de fournisseurs que
souhaité. Chaque modification est écrite dans providers.json et le
gestionnaire est rechargé tout de suite : aucun redémarrage nécessaire.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QComboBox,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
)

from gui.workers import ProviderTestWorker
from translation.ai_manager import (
    PROVIDER_TYPES,
    builtin_names,
    get_ai_manager,
    load_custom_configs,
    save_custom_configs,
)


# Modèles d'adresses pré-remplies selon le fournisseur choisi
PRESETS = [
    ("Personnalisé", "openai_compatible", "", ""),
    ("OpenAI", "openai_compatible", "https://api.openai.com/v1", "gpt-5-mini"),
    ("Mistral", "openai_compatible", "https://api.mistral.ai/v1",
     "mistral-small-latest"),
    ("DeepSeek", "openai_compatible", "https://api.deepseek.com/v1",
     "deepseek-chat"),
    ("xAI (Grok)", "openai_compatible", "https://api.x.ai/v1",
     "grok-4-1-fast-non-reasoning"),
    ("Together AI", "openai_compatible", "https://api.together.xyz/v1", ""),
    ("Ollama (local)", "openai_compatible", "http://localhost:11434/v1", ""),
    ("Anthropic (Claude)", "anthropic", "", "claude-sonnet-4-5"),
    ("Google Gemini", "gemini", "", "gemini-3.1-flash-lite"),
]


class ProvidersPanel(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.manager = get_ai_manager()
        self.test_worker = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        description = QLabel(
            "Les fournisseurs sont essayés dans l'ordre de la liste. "
            "Si l'un échoue (quota, clé refusée...), le suivant prend le "
            "relais. Un fournisseur ajouté ici est utilisé immédiatement, "
            "même pendant une traduction."
        )
        description.setWordWrap(True)
        description.setObjectName("Muted")

        self.provider_list = QListWidget()
        self.provider_list.setMinimumHeight(130)
        self.provider_list.itemSelectionChanged.connect(
            self.update_delete_button
        )

        self.delete_button = QPushButton("Supprimer le fournisseur sélectionné")
        self.delete_button.setObjectName("DangerButton")
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self.delete_selected)

        # --- Formulaire d'ajout ---
        form_title = QLabel("AJOUTER UN FOURNISSEUR")
        form_title.setObjectName("FieldLabel")

        self.preset_combo = QComboBox()
        for label, _, _, _ in PRESETS:
            self.preset_combo.addItem(label)
        self.preset_combo.currentIndexChanged.connect(self.apply_preset)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Nom (ex. Mistral)")

        self.type_combo = QComboBox()
        for key, label in PROVIDER_TYPES.items():
            self.type_combo.addItem(label, key)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(
            "Adresse de l'API (ex. https://api.mistral.ai/v1)"
        )

        self.model_input = QLineEdit()
        self.model_input.setPlaceholderText("Modèle (ex. mistral-small-latest)")

        self.key_input = QLineEdit()
        self.key_input.setPlaceholderText("Clé API")
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)

        buttons = QHBoxLayout()

        self.test_button = QPushButton("Tester")
        self.test_button.clicked.connect(self.test_provider)

        self.add_button = QPushButton("Ajouter")
        self.add_button.setObjectName("PrimaryButton")
        self.add_button.clicked.connect(self.add_provider)

        buttons.addWidget(self.test_button)
        buttons.addWidget(self.add_button)

        self.status_label = QLabel("")
        self.status_label.setObjectName("Status")
        self.status_label.setWordWrap(True)

        layout.addWidget(description)
        layout.addWidget(self.provider_list)
        layout.addWidget(self.delete_button)
        layout.addSpacing(10)
        layout.addWidget(form_title)
        layout.addWidget(self.preset_combo)
        layout.addWidget(self.name_input)
        layout.addWidget(self.type_combo)
        layout.addWidget(self.url_input)
        layout.addWidget(self.model_input)
        layout.addWidget(self.key_input)
        layout.addLayout(buttons)
        layout.addWidget(self.status_label)

        self.refresh_list()

    # ------------------------------------------------------------------

    def refresh_list(self):

        self.manager.reload()

        self.provider_list.clear()

        for info in self.manager.describe_providers():

            origin = "fichier .env" if info["source"] == "env" else "ajouté ici"

            item = QListWidgetItem(
                f"{info['name']}  —  {info['model']}  ({origin})"
            )
            item.setData(Qt.ItemDataRole.UserRole, info)

            self.provider_list.addItem(item)

        if self.provider_list.count() == 0:
            self.provider_list.addItem(
                "Aucun fournisseur actif. Ajoutes-en un ci-dessous."
            )

        self.update_delete_button()

    def update_delete_button(self):

        item = self.provider_list.currentItem()
        info = item.data(Qt.ItemDataRole.UserRole) if item else None

        self.delete_button.setEnabled(
            bool(info) and info["source"] == "file"
        )

    def apply_preset(self, index):

        _, kind, url, model = PRESETS[index]

        self.type_combo.setCurrentIndex(self.type_combo.findData(kind))
        self.url_input.setText(url)
        self.model_input.setText(model)

        if index > 0 and not self.name_input.text().strip():
            self.name_input.setText(PRESETS[index][0].split(" (")[0])

    def read_form(self):
        """Retourne la configuration saisie, ou None si le formulaire est incomplet."""

        config = {
            "name": self.name_input.text().strip(),
            "type": self.type_combo.currentData(),
            "model": self.model_input.text().strip(),
            "api_key": self.key_input.text().strip(),
        }

        url = self.url_input.text().strip()

        if url:
            config["base_url"] = url

        if not config["name"]:
            self.show_status("Donne un nom au fournisseur.", error=True)
            return None

        if not config["model"]:
            self.show_status("Indique le nom du modèle.", error=True)
            return None

        if not config["api_key"]:
            self.show_status("Colle la clé API.", error=True)
            return None

        if config["type"] == "openai_compatible" and not url:
            self.show_status(
                "Indique l'adresse de l'API (ex. https://api.openai.com/v1).",
                error=True
            )
            return None

        return config

    def show_status(self, message, error=False):

        self.set_status_state("error" if error else "ok")
        self.status_label.setText(message)

    def set_status_state(self, state):

        self.status_label.setProperty("state", state)

        # Force Qt à réappliquer la feuille de style avec la nouvelle valeur
        style = self.status_label.style()
        style.unpolish(self.status_label)
        style.polish(self.status_label)

    # ------------------------------------------------------------------

    def test_provider(self):

        config = self.read_form()

        if config is None:
            return

        self.test_button.setEnabled(False)
        self.add_button.setEnabled(False)
        self.set_status_state("")
        self.status_label.setText("Test en cours...")

        self.test_worker = ProviderTestWorker(self.manager, config, self)
        self.test_worker.succeeded.connect(self.on_test_succeeded)
        self.test_worker.failed.connect(self.on_test_failed)
        self.test_worker.finished.connect(self.on_test_finished)
        self.test_worker.start()

    def on_test_succeeded(self, answer):
        self.show_status(f"Connexion réussie (réponse : {answer[:60]}).")

    def on_test_failed(self, message):
        self.show_status(f"Échec du test : {message}", error=True)

    def on_test_finished(self):
        self.test_button.setEnabled(True)
        self.add_button.setEnabled(True)

    # ------------------------------------------------------------------

    def add_provider(self):

        config = self.read_form()

        if config is None:
            return

        existing = [item["name"].lower() for item in load_custom_configs()]
        existing += [name.lower() for name in builtin_names()]

        if config["name"].lower() in existing:
            self.show_status(
                f"Un fournisseur nommé « {config['name']} » existe déjà.",
                error=True
            )
            return

        configs = load_custom_configs()
        configs.append(config)

        try:
            save_custom_configs(configs)
        except OSError as error:
            self.show_status(f"Enregistrement impossible : {error}", error=True)
            return

        errors = self.manager.reload()

        self.refresh_list()

        problems = [e for e in errors if e.startswith(config["name"])]

        if problems:
            self.show_status(
                f"Enregistré, mais ignoré : {problems[0]}", error=True
            )
            return

        self.name_input.clear()
        self.key_input.clear()
        self.preset_combo.setCurrentIndex(0)
        self.url_input.clear()
        self.model_input.clear()

        self.show_status(
            f"« {config['name']} » ajouté. Il est déjà utilisable."
        )

    def delete_selected(self):

        item = self.provider_list.currentItem()
        info = item.data(Qt.ItemDataRole.UserRole) if item else None

        if not info or info["source"] != "file":
            return

        answer = QMessageBox.question(
            self,
            "Supprimer le fournisseur",
            f"Supprimer « {info['name']} » ?"
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        configs = [
            config for config in load_custom_configs()
            if str(config.get("name", "")).strip().lower()
            != info["name"].lower()
        ]

        save_custom_configs(configs)

        self.manager.reload()
        self.refresh_list()

        self.show_status(f"« {info['name']} » supprimé.")
