# WebtoonTranslator

**WebtoonTranslator** is a Python desktop application designed to automate the translation of webtoon and manga images.

The application combines Optical Character Recognition (OCR), AI-powered translation, image processing and text rendering to produce translated images while preserving their original visual appearance.

## Features

- **OCR:** Extracts text from webtoon and manga images using PaddleOCR.
- **AI translation:** Supports multiple AI providers, including Google Gemini, OpenAI and Anthropic.
- **Image processing:** Cleans text regions and prepares images for translated content.
- **Typesetting:** Places translated text back into images.
- **Desktop interface:** Provides a graphical interface built with PySide6.
- **Modular architecture:** Separates OCR, translation, image processing and rendering components.

## Technologies

- Python 3.11
- PySide6
- PaddleOCR
- Google GenAI
- OpenAI API
- Anthropic API
- OpenCV
- Pillow

## Project Structure

```text
WebtoonTranslator/
├── cleaning/
├── core/
├── gui/
├── ocr/
├── translation/
├── typesetting/
├── samples/
├── main.py
├── requirements.txt
├── README.md
└── .gitignore
```

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/FrankTiako/WebtoonTranslator.git
cd WebtoonTranslator
```

### 2. Create a virtual environment

```bash
py -3.11 -m venv .venv
```

### 3. Activate the environment

On Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## API Configuration

The application requires API credentials for the AI providers you intend to use.

Create a `.env` file in the project root and configure the required environment variables.

**Never commit or share your `.env` file or API keys.**

## Usage

Run the application:

```bash
python main.py
```

## Important Notes

- PaddleOCR may download recognition models during its first execution.
- Internet access may be required for API-based translation and model downloads.
- API availability and usage limits depend on the selected provider.

## Project Status

WebtoonTranslator is under active development. Some features and components may still be subject to changes.

## License

MIT LICENCE.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Les tests n'utilisent ni PaddleOCR, ni IA, ni réseau.

## Corriger une bulle

Après une traduction, « Corriger des bulles » ouvre le dossier `_edition`
de la destination : texte et taille de police modifiables, puis recréation
du CBZ / PDF. Le journal des erreurs est dans `logs/`.
