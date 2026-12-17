"""Ekstrakcja tekstu z PDF – metoda wybrana w docs/decisions.md (sekcja 3)."""
import unicodedata
from pathlib import Path

import pdfplumber


def extract_text(pdf_path: str | Path) -> str:
    """Zwraca tekst PDF z zachowanym układem kolumn (layout), znormalizowany NFKC."""
    with pdfplumber.open(pdf_path) as pdf:
        text = "\n".join(page.extract_text(layout=True, x_density=5) for page in pdf.pages)
    # NFKC zamienia ligatury z PDF (np. "ﬁ") na zwykłe litery
    return unicodedata.normalize("NFKC", text)