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