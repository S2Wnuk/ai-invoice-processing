# Zbiór testowy faktur

40 syntetycznych polskich faktur kosztowych w PDF. Każda ma plik ground truth w JSON. Obie implementacje (n8n i Python) przetwarzają dokładnie te same pliki.

## Pochodzenie

Wszystkie faktury są **w pełni syntetyczne**. Wygenerowano je własnym skryptem: szablon HTML, potem render do PDF w Chrome headless. Nazwy firm, adresy, osoby, numery kont i kwoty są losowe. NIP-y mają poprawną sumę kontrolną, ale są losowe i mogą przypadkiem pokrywać się z istniejącymi numerami. Każdy dokument ma w stopce dopisek *„Dokument syntetyczny wygenerowany do celów testowych”*.

Zbiór nie korzysta z zewnętrznych datasetów, więc nie podlega cudzym licencjom.

## Struktura

```
dataset/
├── pdf/
│   ├── dev/            # 25 PDF: strojenie promptu i mapowania
│   └── holdout/        # 15 PDF: tylko do końcowego porównania, NIE stroić na nich
├── ground_truth/
│   ├── dev/            # inv_XXX.json, ta sama nazwa co PDF
│   └── holdout/
├── source/html/        # źródłowe HTML, z których wyrenderowano PDF-y
├── manifest.csv        # metadane i oczekiwany wynik dla każdego pliku
└── README.md
```

Numeracja plików (`inv_001` … `inv_040`) jest losowa, więc nazwa pliku nie zdradza typu przypadku.

## Layouty

| Layout | Styl | Daty | Kwoty | NIP |
|---|---|---|---|---|
| A | klasyczny, tabela 9 kolumn, podsumowanie wg stawek, kwota słownie | `15.01.2026` | `1 234,56` | `123-456-78-90` |
| B | nowoczesny, sprzedawca w nagłówku, termin jako „14 dni (do …)” | `15 stycznia 2026` | `1 234,56 zł` | `PL1234567890` |
| C | kompaktowy, czcionka o stałej szerokości, strony w jednej linii | `2026-01-15` | `1234.56` | `1234567890` |

W layoucie B ekstrakcja tekstu (pypdf) zwraca adres i NIP sprzedawcy **na końcu** tekstu, poza kolejnością czytania. To zamierzone utrudnienie.

## Zmienność

- od 1 do 12 pozycji na fakturze,
- stawki VAT 23%, 8%, 5% i 0%, w tym faktury z kilkoma stawkami,
- ilości ułamkowe (np. `156,27 l`),
- data sprzedaży różna od daty wystawienia w części faktur,
- waluta zawsze PLN.

## Ground truth

Format zgodny ze wspólnym schematem projektu (`document_number`, daty, `currency`, `seller`, `buyer`, `line_items`, sumy).

Zasady:
- **Ground truth zawiera to, co jest wydrukowane na dokumencie**, także wtedy, gdy wartość jest błędna. Ekstrakcja ma odczytać dokument, a nie go poprawiać. Błąd ma wykryć walidacja.
- Wartość nieobecną na dokumencie zapisujemy jako `null`.
- Daty w formacie ISO `YYYY-MM-DD`, NIP jako 10 cyfr bez prefiksu `PL` i bez kresek, kwoty jako liczby z 2 miejscami po przecinku.

## Podział i przypadki błędne

| | dev | holdout | razem |
|---|---|---|---|
| poprawne (`valid`) | 19 | 11 | 30 |
| z błędem (`needs_review`) | 6 | 4 | 10 |
| razem | 25 | 15 | 40 |

Holdout zawiera po 5 faktur z każdego layoutu.

Wstrzyknięte błędy, po jednej fakturze na typ:

| Kod | Opis | Split |
|---|---|---|
| `SELLER_TAX_ID_MISSING` | brak NIP sprzedawcy | dev |
| `SELLER_TAX_ID_CHECKSUM` | NIP sprzedawcy z błędną cyfrą kontrolną | holdout |
| `BUYER_TAX_ID_FORMAT` | NIP nabywcy ma 9 cyfr | dev |
| `LINES_SUM_NE_TOTALS` | podsumowanie pomija ostatnią pozycję | dev |
| `VAT_TOTAL_WRONG` | VAT w podsumowaniu policzony stawką 22% zamiast 23% | holdout |
| `GROSS_NE_NET_PLUS_VAT` | brutto z przestawionymi cyframi | dev |
| `LINE_NET_NE_QTY_X_PRICE` | wartość netto pozycji ≠ ilość × cena | holdout |
| `DUE_DATE_MISSING` | brak terminu płatności | dev |
| `DUE_BEFORE_ISSUE` | termin płatności przed datą wystawienia | holdout |
| `DOCUMENT_NUMBER_MISSING` | brak numeru faktury | dev |

Kody są propozycją nazw błędów dla `validation-spec.md`. Jedna faktura może naruszać kilka reguł naraz. Na przykład przy `LINES_SUM_NE_TOTALS` suma VAT z pozycji też nie zgadza się z VAT faktury. `manifest.csv` podaje błąd **wstrzyknięty**, a walidator może zgłosić więcej.

## manifest.csv

Kolumny: `file`, `split`, `layout`, `num_line_items`, `vat_rates`, `sale_date_differs`, `case_type`, `injected_defect`, `defect_description`, `expected_status`.

## Weryfikacja zbioru

Przed dodaniem do repo sprawdzono, że:
- wszystkie poprawne faktury przechodzą kontrolę NIP, dat i arytmetyki (tolerancja 0,01),
- każda błędna faktura narusza regułę odpowiadającą wstrzykniętemu błędowi,
- pypdf wyciąga z każdego PDF-u numer faktury, oba NIP-y, sumę netto i brutto.

Wygenerowano: 2026-12-16.
