# AI Invoice Processing Automation

Automatyzacja ekstrakcji danych z faktur kosztowych PDF z użyciem LLM, zbudowana dwukrotnie: w **n8n** (low-code) i we własnym backendzie **Python / FastAPI**. Obie wersje realizują ten sam proces na tych samych danych, z tym samym modelem, promptem i regułami walidacji. Celem jest uczciwe porównanie podejść.

## Wyniki w skrócie

40 faktur (dev + holdout), lokalny model `qwen3:8b`:

| | n8n | Python |
|---|---|---|
| Dokładność odczytu pól | 96,7% | **99,7%** |
| Faktury z błędami wykryte | 10/10 | 10/10 |
| Fałszywe alarmy (poprawna faktura do ręcznej weryfikacji) | 6/30 | **0/30** |
| Czas na fakturę (mediana, dominuje LLM) | 58,5 s | 56,7 s |
| Czas budowy | ~1 dzień | ~2 dni |
| Testy automatyczne | – | 58 (pytest) |

- **Jakość zależy od ekstrakcji tekstu z PDF, nie od narzędzia.** Wbudowany ekstraktor n8n gubi układ kolumn, przez co model myli wartości w pozycjach faktury. Python z `pdfplumber` (tryb layout) zachowuje układ.
- **LLM trzeba weryfikować regułami.** Model zmyślił NIP sprzedawcy, przeliczył cenę zamiast ją przepisać i wpisał złą walutę – wszystko to wyłapała deterministyczna walidacja.
- **n8n daje szybszy start, Python – testy, API i przewidywalną jakość.**

Pełna analiza: [`docs/comparison.md`](docs/comparison.md) · decyzje projektowe z pomiarami: [`docs/decisions.md`](docs/decisions.md)

## Proces

```mermaid
flowchart LR
    PDF[Faktura PDF] --> TXT[Ekstrakcja tekstu]
    TXT --> LLM["LLM (Ollama, qwen3:8b)<br/>JSON wg schematu"]
    LLM --> VAL["Normalizacja + walidacja<br/>(validation-spec.md)"]
    VAL --> DB[(PostgreSQL)]
    DB --> S{Status}
    S -->|brak błędów| OK[valid]
    S -->|błędy biznesowe| NR[needs_review]
    S -->|zła struktura JSON| F[failed]
```

Model AI wyłącznie **odczytuje** dane. Nie zatwierdza faktur ani nie podejmuje decyzji. Poprawność sprawdzają deterministyczne reguły (NIP z sumą kontrolną, zgodność kwot pozycji i sum, daty, duplikaty), a dokumenty z błędami trafiają do ręcznej weryfikacji.

## Demo

**Workflow n8n**: pętla po fakturach, wywołanie LLM, walidacja (node Code), zapis do bazy i podsumowanie przebiegu.

![Workflow n8n](docs/img/n8n_workflow.png)

**API Python (FastAPI)**: wysłanie faktury PDF i odczyt wyniku, z automatyczną dokumentacją.

![FastAPI /docs](docs/img/api_docs.png)

Przykład z `GET /invoices/13`: na fakturze brakuje NIP sprzedawcy, a model wpisał w to miejsce NIP nabywcy. Walidacja to wyłapała i skierowała fakturę do ręcznej weryfikacji:

```json
{
  "id": 13,
  "pipeline": "n8n",
  "file_name": "inv_018.pdf",
  "status": "needs_review",
  "document_number": "FV/43/09/2026",
  "seller": { "name": "Nadbrzeże Systemy IT sp. z o.o.", "tax_id": "6987509597" },
  "buyer":  { "name": "Topaz Serwis sp.j.",              "tax_id": "6987509597" },
  "line_items": [ "..." ],
  "errors": [
    { "code": "SELLER_EQUALS_BUYER", "field": "seller.tax_id", "message": "NIP sprzedawcy jest równy NIP nabywcy" }
  ]
}
```

## Stos technologiczny

| Obszar | n8n | Python |
|---|---|---|
| Ekstrakcja PDF | node Extract From File | `pdfplumber` (layout) |
| LLM | Ollama `qwen3:8b`, structured output (JSON Schema) | to samo, `httpx` |
| Walidacja struktury | node Code (JavaScript) | Pydantic |
| Walidacja biznesowa | node Code (JavaScript) | moduł `validation.py` |
| Baza danych | node Postgres (jedno zapytanie CTE = jedna transakcja) | SQLAlchemy 2.0 (ORM) |
| Interfejs | workflow uruchamiany ręcznie | FastAPI: `POST /invoices`, `GET /invoices/{id}` |
| Testy | ewaluacja end-to-end | pytest (58 testów) + ewaluacja end-to-end |
| Infrastruktura | Docker Compose (PostgreSQL, n8n) | |

## Struktura repozytorium

```
├── dataset/              # 40 syntetycznych faktur PDF + ground truth (dev / holdout)
├── shared/               # wspólne dla obu pipeline'ów
│   ├── schema/           #   schemat JSON odpowiedzi LLM
│   ├── prompts/          #   prompt ekstrakcji
│   └── validation-spec.md  # reguły walidacji, kody błędów, tolerancje
├── n8n/                  # eksport workflow n8n
├── python/
│   ├── app/              # extract, llm, models, validation, db, pipeline, main (API)
│   └── tests/            # pytest
├── db/init/              # schemat bazy (tworzony przy pierwszym starcie kontenera)
├── evaluation/           # skrypt ewaluacji obu pipeline'ów względem ground truth
├── results/              # wyniki ewaluacji (CSV + podsumowania)
├── experiments/          # testy doboru modelu, promptu i metody ekstrakcji
└── docs/                 # decisions.md, comparison.md
```

## Dane testowe

40 w pełni syntetycznych polskich faktur w 3 układach graficznych: PLN, NIP z sumą kontrolną, stawki VAT 23/8/5/0%, od 1 do 12 pozycji. 10 faktur zawiera kontrolowane błędy, m.in. błędny lub brakujący NIP, niespójne sumy, brak terminu płatności i termin płatności przed datą wystawienia. Zbiór podzielono na **dev** (25 faktur, do strojenia) i **holdout** (15 faktur, wyłącznie do porównania końcowego). Szczegóły: [`dataset/README.md`](dataset/README.md).

## Uruchomienie

**Wymagania:** Docker, [Ollama](https://ollama.com) z modelem `qwen3:8b` (`ollama pull qwen3:8b`), Python 3.12+.

### 1. Infrastruktura

```bash
cp .env.example .env          # ustaw własne hasło do bazy
docker compose up -d          # PostgreSQL (port 5433) i n8n (http://localhost:5678)
```

Schemat bazy tworzy się automatycznie przy pierwszym starcie.

### 2. Pipeline n8n

1. Otwórz http://localhost:5678 i załóż lokalne konto.
2. **Import from file** → `n8n/invoice_workflow.json`.
3. W node'zie `Save` utwórz połączenie Postgres: host `postgres`, port `5432`, baza i użytkownik z `.env`.
4. **Execute workflow** – przetworzy faktury z `dataset/pdf/dev`.

### 3. Pipeline Python

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r python/requirements.txt
cd python

pytest                                     # testy
python -m app.pipeline ../dataset/pdf/dev  # przetwarzanie partii
uvicorn app.main:app                       # API, dokumentacja: http://localhost:8000/docs
```

### 4. Ewaluacja

```bash
python evaluation/evaluate.py dev       # lub: holdout
```

Wynik: `results/results_<split>.csv` (wiersz na fakturę i pipeline) oraz `results/summary_<split>.md`.

## Ograniczenia

Dane syntetyczne (3 układy, tylko PLN, bez skanów), mała próba (40 faktur), jeden komputer z lokalnym modelem. Szczegóły w [`docs/comparison.md`](docs/comparison.md#ograniczenia).
