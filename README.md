# AI Invoice Processing Automation

> **Status:** w trakcie realizacji

Automatyzacja ekstrakcji danych z faktur kosztowych PDF z użyciem LLM, zaimplementowana dwukrotnie: w **n8n** (low-code) i we własnym backendzie **Python / FastAPI**. Obie wersje realizują ten sam proces na tych samych danych. Celem jest porównanie podejść pod kątem dokładności, czasu przetwarzania, obsługi błędów i łatwości utrzymania.

## Proces

```
PDF → ekstrakcja tekstu → LLM (JSON wg schematu) → normalizacja → walidacja → PostgreSQL → powiadomienie
                                                                       │
                                                                       └─ błędy → status needs_review
```

Model AI wyłącznie **odczytuje** dane. Nie zatwierdza faktur ani nie podejmuje decyzji. Poprawność sprawdzają deterministyczne reguły walidacji, a dokumenty z błędami trafiają do ręcznej weryfikacji.

## Stos technologiczny

| Obszar | Wersja n8n | Wersja Python |
|---|---|---|
| Orkiestracja | workflow n8n | FastAPI |
| LLM | Ollama, `qwen3:8b` (lokalnie) | Ollama, `qwen3:8b` (lokalnie) |
| Struktura danych | wspólny JSON Schema | Pydantic |
| Walidacja | node Code | moduł Python |
| Baza danych | PostgreSQL | PostgreSQL + SQLAlchemy |
| Testy | przypadki testowe workflow | pytest |
| Infrastruktura | Docker Compose | Docker Compose |

Obie implementacje korzystają z tego samego modelu, promptu, schematu JSON i reguł walidacji.

## Struktura repozytorium

```
├── dataset/            # 40 syntetycznych faktur PDF + ground truth (dev / holdout)
├── shared/
│   ├── schema/         # schemat JSON odpowiedzi LLM
│   ├── prompts/        # prompt ekstrakcji
│   └── validation-spec.md   # reguły walidacji, kody błędów, tolerancje
├── experiments/        # testy doboru modelu, promptu i metody ekstrakcji tekstu
├── docs/decisions.md   # decyzje projektowe z uzasadnieniem i wynikami
├── n8n/                # (planowane) workflow n8n
├── python-backend/     # (planowane) backend FastAPI
└── comparison/         # (planowane) wyniki porównania
```

## Dane testowe

40 w pełni syntetycznych polskich faktur w 3 układach graficznych: PLN, NIP z sumą kontrolną, stawki VAT 23/8/5/0%, od 1 do 12 pozycji. 10 faktur zawiera kontrolowane błędy, m.in. błędny lub brakujący NIP, niespójne sumy, brak terminu płatności i termin płatności przed datą wystawienia. Zbiór podzielono na **dev** (25 faktur, do strojenia) i **holdout** (15 faktur, wyłącznie do porównania końcowego). Szczegóły: [`dataset/README.md`](dataset/README.md).

## Postęp

- [x] Zbiór testowy z ground truth i podziałem dev / holdout
- [x] Wybór modelu LLM ([decyzja](docs/decisions.md))
- [x] Schemat JSON i prompt ekstrakcji
- [x] Specyfikacja walidacji
- [x] Wybór metody ekstrakcji tekstu z PDF
- [ ] Infrastruktura: Docker Compose (PostgreSQL, n8n)
- [ ] Implementacja n8n
- [ ] Implementacja Python / FastAPI
- [ ] Porównanie obu implementacji na zbiorze holdout

## Uruchomienie

Instrukcja zostanie dodana wraz z infrastrukturą Docker Compose.

Eksperymenty z ekstrakcją wymagają lokalnej [Ollamy](https://ollama.com) z modelem `qwen3:8b`:

```bash
python -m venv .venv && source .venv/bin/activate
pip install pypdf pdfplumber
python experiments/llm_test.py dataset/pdf/dev/inv_001.pdf qwen3:8b nothink
```
