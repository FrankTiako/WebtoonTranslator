
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types
from openai import OpenAI


class AIManager:

    def __init__(self):

        load_dotenv()

        self.providers = []

        self.current_provider = None

        self._initialize_providers()

    def _initialize_providers(self):

        # Gemini
        if os.getenv("GEMINI_API_KEY"):
            self.providers.append({
                "name": "Gemini",
                "model": "gemini-3.1-flash-lite",
                "client": genai.Client(
                    api_key=os.getenv("GEMINI_API_KEY")
                )
            })

        # GroqCloud
        if os.getenv("GROQ_API_KEY"):
            self.providers.append({
                "name": "Groq",
                "model": "qwen/qwen3.8-27b",
                "client": OpenAI(
                    api_key=os.getenv("GROQ_API_KEY"),
                    base_url="https://api.groq.com/openai/v1"
                )
            })

        # OpenRouter (Particle AI gratuit)
        if os.getenv("OPENROUTER_API_KEY"):
            self.providers.append({
                "name": "OpenRouter",
                "model": "particle-ai/particle-1:free",
                "client": OpenAI(
                    api_key=os.getenv("OPENROUTER_API_KEY"),
                    base_url="https://openrouter.ai/api/v1"
                )
            })

        # # Grok
        # if os.getenv("XAI_API_KEY"):
        #     self.providers.append({
        #         "name": "Grok",
        #         "model": "grok-4-1-fast-non-reasoning",
        #         "client": OpenAI(
        #             api_key=os.getenv("XAI_API_KEY"),
        #             base_url="https://api.x.ai/v1"
        #         )
        #     })

        # # Claude
        # if os.getenv("ANTHROPIC_API_KEY"):
        #     self.providers.append({
        #         "name": "Claude",
        #         "model": "claude-sonnet-4-5",
        #         "client": Anthropic(
        #             api_key=os.getenv("ANTHROPIC_API_KEY")
        #         )
        #     })

        # # GPT
        # if os.getenv("OPENAI_API_KEY"):
        #     self.providers.append({
        #         "name": "GPT",
        #         "model": "gpt-5-mini",
        #         "client": OpenAI(
        #             api_key=os.getenv("OPENAI_API_KEY")
        #         )
        #     })

        if not self.providers:
            raise ValueError(
                "Aucun fournisseur IA n'est configuré."
            )

        print(
            "Fournisseurs disponibles :",
            " -> ".join(
                provider["name"]
                for provider in self.providers
            )
        )
    
    
    def generate(self, prompt, temperature=0.2, json_mode=False):

        for index, provider in enumerate(self.providers):

            print(f"Requête envoyée à {provider['name']}...")

            for attempt in range(3):

                try:

                    if provider["name"] == "Gemini":

                        config = types.GenerateContentConfig(
                            temperature=temperature,
                            response_mime_type=(
                                "application/json" if json_mode else None
                            )
                        )

                        response = provider["client"].models.generate_content(
                            model=provider["model"],
                            contents=prompt,
                            config=config
                        )

                        result = response.text

                    elif provider["name"] == "Groq":
                        options = {
                            "model": provider["model"],
                            "messages": [
                                {"role": "user", "content": prompt}
                            ]
                        }

                        options["temperature"] = temperature
                        options["max_completion_tokens"] = 4096

                        if json_mode:
                            options["response_format"] = {
                                "type": "json_object"
                            }

                        response = provider["client"].chat.completions.create(
                            **options
                        )

                        result = response.choices[0].message.content

                    elif provider["name"] == "OpenRouter":
                        options = {
                            "model": provider["model"],
                            "messages": [
                                {"role": "user", "content": prompt}
                            ],
                            "temperature": temperature,
                            "max_tokens": 4096,
                            "reasoning_effort": "none"
                        }

                        if json_mode:
                            options["response_format"] = {
                                "type": "json_object"
                            }

                        response = provider["client"].chat.completions.create(
                            **options
                        )

                        result = response.choices[0].message.content

                    if not result or not result.strip():

                        print(
                            f"{provider['name']} a retourné une réponse vide. "
                            "Passage au fournisseur suivant."
                        )

                        break

                    self.current_provider = provider["name"]

                    print(f"Réponse obtenue avec {provider['name']}.")

                    return result.strip()

                except Exception as error:

                    status = self._get_status_code(error)

                    # Quota ou limitation de débit
                    if status == 429 or str(status) == "RESOURCE_EXHAUSTED":

                        print(
                            f"Quota ou limite de débit atteint chez "
                            f"{provider['name']}."
                        )

                        break

                    # Erreur d'authentification ou d'autorisation
                    if status in (401, 403):

                        print(
                            f"Accès refusé chez {provider['name']} "
                            f"(HTTP {status}). Passage au fournisseur suivant."
                        )

                        break

                    # Crédit ou solde insuffisant
                    error_message = str(error).lower()

                    if any(term in error_message for term in (
                        "credit balance is too low",
                        "insufficient_quota",
                        "insufficient credits",
                        "billing",
                    )):

                        print(
                            f"Crédits insuffisants chez {provider['name']}. "
                            "Passage au fournisseur suivant."
                        )

                        break

                    # Requête invalide
                    if status == 400:

                        raise RuntimeError(
                            f"Requête invalide chez {provider['name']} : {error}"
                        ) from error

                    # Erreur temporaire : nouvelle tentative
                    if self._is_temporary_error(error):

                        if attempt < 2:

                            delay = 2 ** (attempt + 1)

                            print(
                                f"Erreur temporaire chez {provider['name']}. "
                                f"Nouvel essai dans {delay} secondes..."
                            )

                            time.sleep(delay)
                            continue

                        print(
                            f"{provider['name']} reste indisponible."
                        )

                        break

                    # Erreur inconnue : ne pas masquer le problème
                    raise RuntimeError(
                        f"Erreur inattendue chez {provider['name']} : {error}"
                    ) from error

            if index < len(self.providers) - 1:

                print(
                    f"Basculement vers "
                    f"{self.providers[index + 1]['name']}..."
                )

        raise RuntimeError(
            "Tous les fournisseurs IA disponibles ont échoué."
        )


    def _get_status_code(self, error):

        return (
            getattr(error, "status_code", None)
            or getattr(error, "code", None)
        )

    def _is_temporary_error(self, error):

        status = self._get_status_code(error)

        if isinstance(status, int) and 500 <= status <= 599:
            return True

        error_name = type(error).__name__.lower()

        temporary_names = (
            "servererror",
            "connectionerror",
            "timeout",
        )

        return any(
            name in error_name
            for name in temporary_names
        )


