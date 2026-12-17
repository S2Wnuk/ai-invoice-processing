# Porównanie: n8n vs Python

Ten sam proces – faktura PDF → tekst → LLM → walidacja → PostgreSQL – zbudowany dwa razy
i uruchomiony na tych samych danych.

## Warunki porównania

Wspólne dla obu pipeline'ów:

| Element | Wartość |
|---|---|
| Model | `qwen3:8b` lokalnie (Ollama), bez trybu myślenia, `temperature 0` |
| Prompt i schemat JSON | te same pliki: `shared/prompts/`, `shared/schema/` |
| Reguły walidacji | `shared/validation-spec.md` (te same kody i tolerancje) |
| Baza danych | te same tabele, kolumna `pipeline` rozróżnia źródło |
| Dane | 40 syntetycznych faktur, 3 layouty; dev 25 (6 z błędami), holdout 15 (4 z błędami) |
| Sprzęt | MacBook Air M5, 16 GB RAM; oba przebiegi przy działającym Dockerze, jeden po drugim |

Jedyna świadoma różnica: **ekstrakcja tekstu z PDF**. n8n używa wbudowanego node'a
Extract From File (tekst płaski, bez układu kolumn), Python – `pdfplumber` w trybie layout
(wybór uzasadniony w `docs/decisions.md`, sekcja 3).

Ewaluacja: `evaluation/evaluate.py` czyta wyniki z bazy i porównuje każde pole z ground truth
(kwoty z tolerancją pół grosza, opisy pozycji z podobieństwem ≥ 85%). Nie korzysta z kodu
żadnego z pipeline'ów.

## Wyniki

### Holdout (15 faktur, nieużywanych przy strojeniu)

| | n8n | Python |
|---|---|---|
| Dokładność pól | 99,5% | **99,7%** |
| Faktury w 100% poprawne | 12/15 | 14/15 |
| Błędy wykryte (status ≠ valid) | 4/4 | 4/4 |
| Błędy wykryte właściwym kodem | 4/4 | 4/4 |
| Fałszywe alarmy | 2/11 | **0/11** |
| Czas LLM – mediana | 56,1 s | 56,9 s |
| Narzut poza LLM – mediana | 106 ms | 77 ms |

### Dev (25 faktur)

| | n8n | Python |
|---|---|---|
| Dokładność pól | 95,1% | **99,7%** |
| Faktury w 100% poprawne | 18/25 | 22/25 |
| Błędy wykryte (status ≠ valid) | 6/6 | 6/6 |
| Błędy wykryte właściwym kodem | 5/6 | 5/6 |
| Fałszywe alarmy | 4/19 | **0/19** |
| Czas LLM – mediana | 59,7 s | 55,0 s |
| Narzut poza LLM – mediana | 148 ms | 74 ms |

### Razem (40 faktur)

| | n8n | Python |
|---|---|---|
| Dokładność pól | 96,7% | **99,7%** |
| Błędy wykryte | 10/10 | 10/10 |
| Fałszywe alarmy | 6/30 | **0/30** |

Szczegóły (wg layoutu, wg pola, lista rozbieżności): `results/summary_dev.md`, `results/summary_holdout.md`.

## Wnioski

**1. Jakość decyduje ekstrakcja PDF, nie narzędzie.** Model, prompt i walidacja są identyczne.
W n8n niemal wszystkie błędy to przesunięte kolumny w pozycjach faktury (`vat_rate`, `line_vat`,
`quantity`) – skutek płaskiego tekstu. Python z tekstem zachowującym układ ma stabilne 99,7%
na obu zbiorach. W n8n wynik zależy od tego, na ile płaski tekst rozbije tabele: 95,1% w dev,
99,5% w holdoucie. Na 40 fakturach n8n dał 6 fałszywych alarmów, Python żadnego.

**2. Walidacja działa tak samo w obu.** Oba pipeline'y wykryły wszystkie wstrzyknięte błędy.
Fałszywe alarmy n8n to faktury poprawne, w których model źle odczytał dane (głównie pozycje) – walidacja
słusznie skierowała je do sprawdzenia. Błąd jest więc „bezpieczny”: system nie przepuścił
złych danych, tylko dał człowiekowi więcej pracy.

**3. LLM trzeba weryfikować regułami.** Model:
- zmyślił brakujący NIP sprzedawcy, wpisując NIP nabywcy (`inv_018`, oba pipeline'y) – złapane przez `SELLER_EQUALS_BUYER`,
- sam przeliczył cenę jednostkową zamiast ją przepisać (`inv_039`, Python) – złapane przez reguły kwot,
- wpisał walutę `EUR`, choć na fakturze jest „Do zapłaty: 638,91 PLN” (`inv_013`, n8n) – złapane przez `UNSUPPORTED_CURRENCY`.

Prompt zakazuje takich zachowań; dopiero deterministyczna walidacja je wyłapuje.

**4. Wydajność jest praktycznie równa.** Ponad 99% czasu to praca modelu (~1 min na fakturę).
Narzut obu pipeline'ów to ułamek sekundy, więc wybór narzędzia nie wpływa na szybkość.

## Budowa i utrzymanie

| | n8n | Python |
|---|---|---|
| Struktura | 14 node'ów | 7 modułów (`python/app/`) |
| Kod | ~205 linii w node'ach (walidacja JS 135, SQL 58, reszta 12) | 577 linii aplikacji |
| Testy automatyczne | brak – node'a Code nie da się testować w izolacji | 58 testów (pytest), < 3 s |
| Podgląd danych | dane widoczne na każdym kroku, od razu | logi, debugger, testy |
| Historia zmian (git) | eksport JSON; kod node'ów jako jeden długi string | czytelny diff każdej zmiany |
| Obsługa błędów | ustawienie On Error w node'ach | `try/except` dla każdej faktury |
| API | wymaga osobnego webhooka | FastAPI: 2 endpointy + dokumentacja `/docs` |
| Czas budowy | ~1 dzień roboczy | ~2 dni robocze (ze specyfikacją gotową z etapu n8n) |

Obserwacje:
- n8n dał działający proces dwa razy szybciej. Python kosztował więcej czasu, choć korzystał
  z gotowej specyfikacji, schematu i bazy z etapu n8n; w zamian dał testy, API i lepszą jakość.
- „Low-code” nie oznaczał braku kodu: walidacja i zapis do bazy to ok. 200 linii JS i SQL,
  bo n8n nie ma gotowych node'ów do takich reguł.
- Prawdziwy błąd (przepełnienie kolumny przy `inv_010`) ujawnił dopiero pełny przebieg na danych,
  nie testy jednostkowe – w obu podejściach potrzebny jest test end-to-end na realnych plikach.

## Kiedy które narzędzie

**n8n**, gdy liczy się szybki start i przejrzystość dla osób nietechnicznych: prototyp,
integracja gotowych usług (mail, Slack, arkusze), proces zmieniany często przez zespół biznesowy.

**Python**, gdy liczy się kontrola jakości i rozwój: własna logika (tu: ekstrakcja z układem
kolumn), testy automatyczne, wersjonowanie, API dla innych systemów.

W praktyce oba da się łączyć: n8n jako orkiestrator (wyzwalacze, powiadomienia), który wywołuje
endpoint Pythona do ekstrakcji i walidacji.

## Ograniczenia

- Dane syntetyczne: 3 layouty, tylko polskie faktury w PLN; prawdziwe faktury (skany, nietypowe
  układy) wymagałyby OCR i szerszego zbioru.
- Mała próba (25 + 15 faktur) – wyniki pokazują wyraźne różnice, ale nie są statystycznie precyzyjne.
- Jeden komputer i lokalny model; czasy zależą od sprzętu i obciążenia (Docker w tle).
- n8n porównany w wersji bez własnego kodu do ekstrakcji; z node'em wywołującym `pdfplumber`
  jakość byłaby zbliżona do Pythona.
