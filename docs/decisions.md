# Decyzje projektowe

## 1. Zbiór testowy: własne syntetyczne faktury
**Data:** 2026-12-16

Celem projektu jest porównanie dwóch implementacji, a nie zbieranie danych, dlatego zbiór testowy
wygenerowano syntetycznie: 40 polskich faktur PDF w 3 layoutach, wszystkie dane fikcyjne.
Odrzucono dataset Hyperbots, bo nie zawiera NIP, daty sprzedaży ani VAT na poziomie pozycji.
Zbiór zawiera 10 kontrolowanych błędów (NIP, kwoty, daty, braki). Szczegóły: `dataset/README.md`.

## 2. Model LLM: qwen3:8b lokalnie (Ollama), bez trybu myślenia
**Data:** 2026-12-16

**Kryteria:** dokładność ekstrakcji, koszt (priorytet), czas przetwarzania.

| Wariant | Wynik | Czas / fakturę | Uwagi |
|---|---|---|---|
| qwen3:4b-instruct | 21/26 (1 faktura) | ~10 s | błędna konwersja daty (`1103-03-20`), pomylone kolumny |
| qwen3:8b, myślenie włączone | 26/26 (1 faktura) | ~75 s | ok. 4,5× więcej tokenów wyjściowych |
| **qwen3:8b, myślenie wyłączone** | **259/270 = 96% (5 faktur)** | **~35 s** | błędy głównie przy kwotach ze spacją jako separatorem tysięcy |

**Decyzja:** qwen3:8b bez trybu myślenia, koszt 0 zł.

**Parametry:** Ollama 0.40.15, `/api/chat`, `temperature: 0`, `num_ctx: 8192`, `think: false`,
schemat JSON przekazany w `format` (structured output).

**Konsekwencje:**
- Brak kosztów API. Czas przetwarzania zależy od sprzętu (Apple M5, 16 GB RAM).
- Test wstępny objął tylko 5 faktur z zestawu dev. Pełne wyniki będą w porównaniu końcowym.
- Błędy modelu, np. przesunięte kwoty, mają wychwytywać reguły walidacji, a nie sam model.
- Projekt nie pokazuje integracji z płatnym API LLM (patrz niżej).

Po teście wstępnym poprawiono dwuznaczny opis pozycji („Wdrożenie systemu CRM – etap” → „… – moduł sprzedaży”), bo „etap 2” dało się odczytać jako część opisu. Zmiana dotyczyła tylko opisu, kwot ani podziału danych nie zmieniono.


## 3. Ekstrakcja tekstu z PDF: pypdf w trybie `layout`
**Data:** 2026-12-16

**Problem:** w layoucie A (tabela z kwotami typu `2 039,63`) płaski tekst z pypdf jest
dwuznaczny i model mylił kolumny ilość/cena/wartość.

| Wariant (8 faktur layoutu A, dev) | Wynik | Czas śr. |
|---|---|---|
| prompt v1, tekst zwykły | 291/320 = 90,9% | 39 s |
| prompt v2, tekst zwykły | 283/320 = 88,4% | 33 s |
| prompt v2, tryb layout | 313/320 = 97,8% | 41 s |

**Decyzja:** `extract_text(extraction_mode="layout")`. Poprawę dała zmiana ekstrakcji, nie prompt.
Prompt v2 = v1 + dwie zasady (separator tysięcy, przypisanie do kolumn). Zostawione, bo są ogólne
i nieszkodliwe w trybie layout.

**Obserwacja:** przy fakturze bez NIP sprzedawcy (`inv_018`) model zmyślił NIP mimo zakazu w prompcie,
w jednym wariancie przepisując NIP nabywcy. Wniosek: walidacja musi sprawdzać m.in. NIP sprzedawcy ≠ NIP nabywcy.

**Do ustalenia:** czy n8n uzyska porównywalny tekst (node Extract From File).