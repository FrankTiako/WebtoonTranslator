"""Gestionnaire des fournisseurs IA (Gemini, Groq, OpenRouter, et tous ceux
que tu ajoutes toi-même).

Deux sources de fournisseurs :

1. Les fournisseurs "intégrés", activés par une clé dans le fichier .env
   (GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY).
2. Les fournisseurs personnalisés, enregistrés dans providers.json (à la
   racine du projet). Ce fichier est modifié par la page
   Paramètres > Fournisseurs IA, ou à la main.

Le fichier providers.json est surveillé : dès qu'il change, la liste est
rechargée avant la requête suivante, sans redémarrer l'application, même
pendant une traduction en cours.

Les fournisseurs sont essayés dans l'ordre. Si l'un échoue (quota, clé
refusée, panne...), le suivant prend le relais. Un fournisseur en échec
est mis en pause quelques instants pour ne pas être réessayé à chaque
requête.
"""

import json
import os
import threading
import time
from pathlib import Path

from dotenv import load_dotenv

from core.app_logging import log
from core.errors import TranslationCancelled


# Racine du projet : translation/ai_manager.py -> dossier parent du dossier parent
PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROVIDERS_FILE = PROJECT_ROOT / "providers.json"


# Types de fournisseurs pris en charge
PROVIDER_TYPES = {
    "openai_compatible": (
        "Compatible OpenAI (OpenAI, Groq, OpenRouter, Mistral, "
        "DeepSeek, xAI, Ollama...)"
    ),
    "gemini": "Google Gemini",
    "anthropic": "Anthropic (Claude)",
}


# Fournisseurs lus depuis le fichier .env (comportement d'origine conservé)
BUILTIN_PROVIDERS = [
    {
        "name": "Gemini",
        "type": "gemini",
        "model": "gemini-3.1-flash-lite",
        "api_key_env": "GEMINI_API_KEY",
    },
    {
        "name": "Groq",
        "type": "openai_compatible",
        "model": "qwen/qwen3.8-27b",
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "max_tokens_param": "max_completion_tokens",
    },
    {
        "name": "OpenRouter",
        "type": "openai_compatible",
        "model": "particle-ai/particle-1:free",
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        "extra_options": {"reasoning_effort": "none"},
    },
]


# Durées de pause (en secondes) d'un fournisseur selon le type d'échec
PAUSE_SECONDS = {
    "temporary": 30,
    "quota": 60,
    "credits": 600,
    "auth": 600,
    "bad_request": 300,
    "unknown": 60,
    "empty": 30,
}


JSON_SUFFIX = (
    "\n\nRéponds uniquement avec un objet JSON valide, sans texte avant "
    "ni après, et sans balises Markdown."
)


# ----------------------------------------------------------------------
# Lecture / écriture de providers.json (utilisées aussi par l'interface)
# ----------------------------------------------------------------------

def load_custom_configs(path=PROVIDERS_FILE):
    """Retourne la liste des fournisseurs personnalisés (liste de dict)."""

    path = Path(path)

    if not path.exists():
        return []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"providers.json illisible : {error}", flush=True)
        return []

    if isinstance(data, dict):
        data = data.get("providers", [])

    if not isinstance(data, list):
        return []

    return [item for item in data if isinstance(item, dict)]


def save_custom_configs(configs, path=PROVIDERS_FILE):
    """Écrit providers.json de façon atomique (fichier temporaire + remplacement)."""

    path = Path(path)
    temp_path = path.with_suffix(".json.tmp")

    temp_path.write_text(
        json.dumps(configs, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    os.replace(temp_path, path)


def builtin_names():
    return [config["name"] for config in BUILTIN_PROVIDERS]


def _clean_json(text):
    """Retire les balises ```json et le texte autour d'un objet JSON."""

    text = text.strip()

    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()

    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    ends = [i for i in (text.rfind("}"), text.rfind("]")) if i != -1]

    if starts and ends and min(starts) < max(ends):
        return text[min(starts):max(ends) + 1]

    return text


# ----------------------------------------------------------------------
# Gestionnaire
# ----------------------------------------------------------------------

class AIManager:

    def __init__(self, providers_file=PROVIDERS_FILE):

        self.providers_file = Path(providers_file)

        self.providers = []
        self.current_provider = None
        self.load_errors = []

        self._lock = threading.RLock()
        self._file_signature = None

        self.reload()

    # ------------------------------------------------------------------
    # Chargement
    # ------------------------------------------------------------------

    def _current_signature(self):

        try:
            return self.providers_file.stat().st_mtime_ns
        except OSError:
            return None

    def reload(self):
        """Relit .env et providers.json et reconstruit la liste.

        Peut être appelée à tout moment, depuis n'importe quel thread.
        Retourne la liste des messages d'erreur (fournisseurs ignorés).
        """

        load_dotenv(override=True)

        with self._lock:

            previous = {
                provider["name"]: provider
                for provider in self.providers
            }

            providers = []
            errors = []
            names = set()

            sources = [
                (config, "env") for config in BUILTIN_PROVIDERS
            ] + [
                (config, "file")
                for config in load_custom_configs(self.providers_file)
            ]

            for config, source in sources:

                name = str(config.get("name", "")).strip()

                if not name:
                    errors.append("Un fournisseur sans nom a été ignoré.")
                    continue

                if name.lower() in names:
                    errors.append(f"{name} : nom en double, ignoré.")
                    continue

                try:
                    provider = self._build_provider(config, source)
                except Exception as error:
                    errors.append(f"{name} : {error}")
                    continue

                # Un fournisseur intégré sans clé n'est tout simplement pas actif
                if provider is None:
                    continue

                names.add(name.lower())

                # On garde la pause en cours si la configuration n'a pas changé
                old = previous.get(name)

                if old and old["signature"] == provider["signature"]:
                    provider["cooldown_until"] = old["cooldown_until"]
                    provider["json_mode"] = old["json_mode"]

                providers.append(provider)

            self.providers = providers
            self.load_errors = errors
            self._file_signature = self._current_signature()

        if providers:
            print(
                "Fournisseurs disponibles :",
                " -> ".join(provider["name"] for provider in providers),
                flush=True
            )
        else:
            print("Aucun fournisseur IA configuré pour le moment.", flush=True)

        for error in errors:
            print(f"Fournisseur ignoré - {error}", flush=True)

        return errors

    def _reload_if_changed(self):

        if self._current_signature() != self._file_signature:
            self.reload()

    def _build_provider(self, config, source):

        name = str(config["name"]).strip()
        kind = config.get("type", "openai_compatible")

        if kind not in PROVIDER_TYPES:
            raise ValueError(f"type inconnu « {kind} »")

        api_key = config.get("api_key")

        if not api_key and config.get("api_key_env"):
            api_key = os.getenv(config["api_key_env"])

        if not api_key:
            if source == "env":
                return None
            raise ValueError("clé API manquante")

        model = str(config.get("model", "")).strip()

        if not model:
            raise ValueError("nom du modèle manquant")

        base_url = str(config.get("base_url") or "").strip() or None

        if kind == "openai_compatible" and not base_url:
            base_url = "https://api.openai.com/v1"

        client = self._build_client(kind, api_key, base_url)

        return {
            "name": name,
            "type": kind,
            "model": model,
            "client": client,
            "source": source,
            "max_tokens": int(config.get("max_tokens", 4096)),
            "max_tokens_param": config.get("max_tokens_param", "max_tokens"),
            "extra_options": dict(config.get("extra_options") or {}),
            "json_mode": True,
            "cooldown_until": 0,
            "signature": (kind, model, base_url, api_key),
        }

    def _build_client(self, kind, api_key, base_url):

        # Les SDK sont importés ici pour qu'un SDK manquant ne bloque
        # que les fournisseurs qui en ont besoin.
        if kind == "gemini":
            from google import genai
            return genai.Client(api_key=api_key)

        if kind == "anthropic":
            from anthropic import Anthropic

            if base_url:
                return Anthropic(api_key=api_key, base_url=base_url)

            return Anthropic(api_key=api_key)

        from openai import OpenAI
        return OpenAI(api_key=api_key, base_url=base_url)

    # ------------------------------------------------------------------
    # Informations pour l'interface
    # ------------------------------------------------------------------

    def describe_providers(self):
        """Liste simple (nom, type, modèle, source) des fournisseurs actifs."""

        with self._lock:
            return [
                {
                    "name": provider["name"],
                    "type": provider["type"],
                    "model": provider["model"],
                    "source": provider["source"],
                }
                for provider in self.providers
            ]

    # ------------------------------------------------------------------
    # Génération
    # ------------------------------------------------------------------

    def generate(
        self,
        prompt,
        temperature=0.2,
        json_mode=False,
        cancel_check=None
    ):
        """Envoie le prompt au premier fournisseur disponible.

        cancel_check : fonction sans argument qui renvoie True quand
        l'utilisateur demande l'arrêt. Si elle est fournie, la requête
        est interrompue en moins d'une demi-seconde (lève
        TranslationCancelled).
        """

        self._reload_if_changed()

        with self._lock:
            providers = list(self.providers)

        if not providers:
            raise RuntimeError(
                "Aucun fournisseur IA n'est configuré. Ajoutes-en un dans "
                "Paramètres > Fournisseurs IA."
            )

        # Les fournisseurs en pause passent après les autres ; s'ils le
        # sont tous, on les réessaie quand même.
        now = time.time()

        available = [p for p in providers if p["cooldown_until"] <= now]
        paused = [p for p in providers if p["cooldown_until"] > now]

        queue = available + paused if available else providers

        errors = []

        for index, provider in enumerate(queue):

            if cancel_check and cancel_check():
                raise TranslationCancelled(
                    "Traduction arrêtée par l'utilisateur."
                )

            print(f"Requête envoyée à {provider['name']}...", flush=True)

            result, error_message = self._try_provider(
                provider, prompt, temperature, json_mode, cancel_check
            )

            if result is not None:

                self.current_provider = provider["name"]

                print(f"Réponse obtenue avec {provider['name']}.", flush=True)

                return result

            errors.append(error_message)
            log.warning("Fournisseur IA en échec : %s", error_message)
            print(error_message, flush=True)

            if index < len(queue) - 1:
                print(
                    f"Basculement vers {queue[index + 1]['name']}...",
                    flush=True
                )

        raise RuntimeError(
            "Tous les fournisseurs IA disponibles ont échoué :\n"
            + "\n".join(f"- {message}" for message in errors)
        )

    def _try_provider(
        self,
        provider,
        prompt,
        temperature,
        json_mode,
        cancel_check=None
    ):
        """Essaie un fournisseur (3 tentatives max).

        Retourne (texte, None) en cas de succès, (None, message) sinon.
        """

        name = provider["name"]

        for attempt in range(3):

            try:
                result = self._run_cancellable(
                    lambda: self._call(
                        provider, prompt, temperature, json_mode
                    ),
                    cancel_check
                )

            except TranslationCancelled:
                raise

            except Exception as error:

                kind = self._classify_error(error)

                # Le serveur refuse le mode JSON natif : on le désactive
                # pour ce fournisseur et on réessaie avec une consigne.
                if (
                    kind == "bad_request"
                    and json_mode
                    and provider["type"] == "openai_compatible"
                    and provider["json_mode"]
                ):
                    provider["json_mode"] = False
                    print(
                        f"{name} refuse le mode JSON natif, nouvel essai "
                        "avec une consigne dans le prompt.",
                        flush=True
                    )
                    continue

                # Erreur temporaire : nouvelle tentative
                if kind == "temporary" and attempt < 2:

                    delay = 2 ** (attempt + 1)

                    print(
                        f"Erreur temporaire chez {name}. "
                        f"Nouvel essai dans {delay} secondes...",
                        flush=True
                    )

                    self._sleep(delay, cancel_check)
                    continue

                self._pause(provider, kind)

                return None, f"{name} : {self._short(error)} ({kind})"

            if not result or not str(result).strip():

                self._pause(provider, "empty")

                return None, f"{name} : réponse vide"

            result = str(result).strip()

            if json_mode:
                result = _clean_json(result)

            return result, None

        self._pause(provider, "unknown")

        return None, f"{name} : échec après plusieurs tentatives"

    # ------------------------------------------------------------------
    # Annulation : attente et requête interruptibles
    # ------------------------------------------------------------------

    @staticmethod
    def _sleep(seconds, cancel_check=None):
        """Attend `seconds` secondes, par tranches de 0,2 s, en surveillant
        l'arrêt demandé par l'utilisateur."""

        end = time.time() + seconds

        while True:

            if cancel_check and cancel_check():
                raise TranslationCancelled(
                    "Traduction arrêtée par l'utilisateur."
                )

            remaining = end - time.time()

            if remaining <= 0:
                return

            time.sleep(min(0.2, remaining))

    @staticmethod
    def _run_cancellable(function, cancel_check=None):
        """Exécute `function` (un appel réseau bloquant) dans un thread et
        rend la main dès que l'arrêt est demandé.

        La requête déjà partie ne peut pas être « rappelée » : elle se
        termine toute seule en arrière-plan et son résultat est ignoré.
        """

        if cancel_check is None:
            return function()

        box = {}

        def target():
            try:
                box["value"] = function()
            except BaseException as error:
                box["error"] = error

        thread = threading.Thread(target=target, daemon=True)
        thread.start()

        while thread.is_alive():

            thread.join(0.2)

            if thread.is_alive() and cancel_check():
                raise TranslationCancelled(
                    "Traduction arrêtée par l'utilisateur."
                )

        if "error" in box:
            raise box["error"]

        return box["value"]

    def _call(self, provider, prompt, temperature, json_mode):
        """Un seul appel réseau, selon le type de fournisseur."""

        kind = provider["type"]
        client = provider["client"]
        model = provider["model"]
        extra = provider["extra_options"]

        native_json = (
            json_mode and kind == "openai_compatible" and provider["json_mode"]
        )

        # Gemini a son propre mode JSON ; les autres cas passent par le prompt
        if json_mode and kind != "gemini" and not native_json:
            prompt = prompt + JSON_SUFFIX

        if kind == "gemini":

            from google.genai import types

            config = types.GenerateContentConfig(
                temperature=temperature,
                response_mime_type="application/json" if json_mode else None
            )

            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=config
            )

            return response.text

        if kind == "anthropic":

            options = {
                "model": model,
                "max_tokens": provider["max_tokens"],
                "temperature": temperature,
                "messages": [{"role": "user", "content": prompt}],
            }
            options.update(extra)

            response = client.messages.create(**options)

            return "".join(
                block.text
                for block in response.content
                if getattr(block, "type", "") == "text"
            )

        options = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            provider["max_tokens_param"]: provider["max_tokens"],
        }

        if native_json:
            options["response_format"] = {"type": "json_object"}

        options.update(extra)

        response = client.chat.completions.create(**options)

        return response.choices[0].message.content

    # ------------------------------------------------------------------
    # Test d'une configuration (bouton "Tester" de l'interface)
    # ------------------------------------------------------------------

    def test_config(self, config):
        """Envoie une petite requête à une configuration, sans l'enregistrer.

        Lève une exception explicite en cas d'échec ; retourne la réponse
        du modèle en cas de succès.
        """

        provider = self._build_provider(dict(config), "file")

        if provider is None:
            raise ValueError("clé API manquante")

        result = self._call(
            provider,
            "Réponds uniquement par le mot OK.",
            0.0,
            False
        )

        if not result or not str(result).strip():
            raise ValueError("le modèle a renvoyé une réponse vide")

        return str(result).strip()

    # ------------------------------------------------------------------
    # Gestion des erreurs
    # ------------------------------------------------------------------

    def _pause(self, provider, kind):

        provider["cooldown_until"] = time.time() + PAUSE_SECONDS.get(kind, 60)

    def _short(self, error):

        message = " ".join(str(error).split())

        if len(message) > 200:
            message = message[:200] + "..."

        return f"{type(error).__name__} : {message}"

    def _get_status_code(self, error):

        return (
            getattr(error, "status_code", None)
            or getattr(error, "code", None)
        )

    def _classify_error(self, error):

        status = self._get_status_code(error)
        message = str(error).lower()

        # Quota ou limitation de débit
        if status == 429 or str(status) == "RESOURCE_EXHAUSTED":
            return "quota"

        # Erreur d'authentification ou d'autorisation
        if status in (401, 403):
            return "auth"

        # Crédit ou solde insuffisant
        if any(term in message for term in (
            "credit balance is too low",
            "insufficient_quota",
            "insufficient credits",
            "billing",
        )):
            return "credits"

        # Requête invalide, ou modèle / adresse inexistants
        if status in (400, 404, 422):
            return "bad_request"

        if self._is_temporary_error(error):
            return "temporary"

        return "unknown"

    def _is_temporary_error(self, error):

        status = self._get_status_code(error)

        if isinstance(status, int) and 500 <= status <= 599:
            return True

        error_name = type(error).__name__.lower()

        return any(
            name in error_name
            for name in (
                "servererror",
                "connectionerror",
                "connecterror",
                "timeout",
                "overloaded",
            )
        )


# ----------------------------------------------------------------------
# Instance partagée : l'interface et le traducteur utilisent la même,
# donc un fournisseur ajouté dans les paramètres est vu immédiatement.
# ----------------------------------------------------------------------

_shared_manager = None
_shared_lock = threading.Lock()


def get_ai_manager():

    global _shared_manager

    with _shared_lock:

        if _shared_manager is None:
            _shared_manager = AIManager()

        return _shared_manager
