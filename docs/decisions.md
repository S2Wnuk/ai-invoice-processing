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


## 3. Ekstrakcja tekstu z PDF: pdfplumber w trybie layout
**Data:** 2026-12-16

**Problem:** w layoucie A (tabela z kwotami typu `2 039,63`) płaski tekst z pypdf jest
dwuznaczny i model mylił kolumny ilość/cena/wartość.

**Krok 1:** test na 8 fakturach layoutu A (dev):

| Wariant | Wynik | Czas śr. |
|---|---|---|
| prompt v1, pypdf zwykły | 291/320 = 90,9% | 39 s |
| prompt v2, pypdf zwykły | 283/320 = 88,4% | 33 s |
| prompt v2, pypdf layout | 313/320 = 97,8% | 41 s |

Poprawę dała zmiana ekstrakcji, nie prompt. Prompt v2 = v1 + dwie zasady (separator tysięcy,
przypisanie do kolumn). Zostawione, bo są ogólne i nieszkodliwe.

**Krok 2:** pełny zestaw dev (25 faktur), prompt v2:

| Ekstraktor | Razem | Layout A | Layout B | Layout C | Błędy NIP | Błędy w kwotach |
|---|---|---|---|---|---|---|
| pypdf zwykły | 95,9% | 91,4% | 96,5% | 99,7% | 14 | wiele |
| pypdf layout | 97,8% | 97,9% | 96,0% | 99,7% | 17 | kilka |
| **pdfplumber layout** | **98,5%** | 95,6% | **100%** | 99,7% | **2** | **0** |

pypdf w trybie layout gubił adres i NIP sprzedawcy z nagłówka faktur B (8 z 9 faktur), przez co
model przepisywał NIP nabywcy. pdfplumber (`layout=True, x_density=5`) zachowuje cały tekst i kolumny.
Pozostałe błędy pdfplumbera są wyłącznie tekstowe: podwójne spacje w nazwach (usuwane przez normalizację)
i opisy pozycji ucięte przy złamaniu wiersza tabeli.

Czas przebiegu pdfplumber (śr. 76 s) jest niewiarygodny: w trakcie testu działała instalacja Dockera.
Rzeczywisty czas zostanie zmierzony w porównaniu końcowym.

**Decyzja:** `pdfplumber`, `extract_text(layout=True, x_density=5)`. Model, prompt i ekstraktor zamrożone.

**Obserwacja:** przy fakturze bez NIP sprzedawcy (`inv_018`) model zmyślił NIP mimo zakazu w prompcie,
w jednym wariancie przepisując NIP nabywcy. Wniosek: walidacja musi sprawdzać m.in. NIP sprzedawcy ≠ NIP nabywcy.

**n8n:** zob. sekcja 4.

## 4. Pipeline n8n

- **Ekstrakcja z PDF:** wbudowany node Extract From File. Daje płaski tekst bez układu kolumn
  (jak pypdf zwykły z sekcji 3). Zostawiony świadomie: n8n porównujemy w wersji „bez kodu”,
  a różnica w dokładności wynika z ekstraktora, nie z modelu. Przykład: `inv_021` – model przesunął
  kolumny w pozycjach, walidacja zwróciła `needs_review` (7 błędów).
- **Walidacja:** node Code (JavaScript) z regułami z `shared/validation-spec.md`. n8n nie ma
  gotowych node'ów do takich reguł, więc nawet w low-code ta część to kod.
- **Jedna faktura naraz:** Loop Over Items (batch 1). Ollama i tak obsługuje jedno zapytanie
  naraz, a pętla pozwala zmierzyć czas każdej faktury osobno.
- **Pomiar czasu:** `total_duration_ms` = od ekstrakcji tekstu do końca walidacji (bez odczytu
  pliku i zapisu do bazy); `llm_duration_ms` = czas podany przez Ollamę. Python mierzy te same odcinki.
- **Zapis do bazy:** jedno zapytanie SQL (CTE) = jedna transakcja: faktura, pozycje, błędy
  i sprawdzenie duplikatu. Dane przekazane jako jeden parametr JSON, bez sklejania SQL.
- **Błąd z pierwszego pełnego przebiegu:** przy `inv_010` model wpisał kwoty w kolumnę `vat_rate`
  (np. 10091). Walidacja dała `needs_review`, ale zapis padł na `NUMERIC(5,2)` i zatrzymał całą partię.
  Poprawki: (1) kolumny liczbowe w bazie bez limitu (`NUMERIC`) – baza przechowuje to, co odczytano,
  o poprawności decyduje walidacja; (2) błąd jednej faktury nie zatrzymuje partii
  (n8n: On Error → Continue w Ollama i Save; Python: obsługa wyjątku osobno dla każdego pliku).
- **Powiadomienie:** node Summary podsumowuje przebieg (liczba faktur w każdym statusie i lista
  do sprawdzenia), widoczne w historii wykonań. Wysyłka na Slack/e-mail to jeden dodatkowy node –
  pominięta, bo nic nie wnosi do porównania.