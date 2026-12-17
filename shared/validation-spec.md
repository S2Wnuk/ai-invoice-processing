# Specyfikacja walidacji

Obie implementacje (n8n i Python) stosują te same kroki, reguły, kody i tolerancje.

## Kolejność przetwarzania
1. **Normalizacja** odpowiedzi LLM (zanim cokolwiek sprawdzimy)
2. **Walidacja strukturalna**: jeśli nie przejdzie → status `failed`
3. **Walidacja biznesowa**: zbiera wszystkie błędy i ostrzeżenia (nie przerywa na pierwszym)
4. **Decyzja**: jest jakikolwiek błąd → `needs_review`, w przeciwnym razie → `valid`

## 1. Normalizacja
| Pole | Operacja |
|---|---|
| `seller.tax_id`, `buyer.tax_id` | usuń prefiks `PL`, spacje i kreski; pusty string → `null` |
| pola tekstowe | obetnij białe znaki na brzegach, zamień wielokrotne spacje na jedną; pusty string → `null` |
| kwoty | zaokrąglij do 2 miejsc po przecinku |

## 2. Walidacja strukturalna → `failed`
| Kod | Warunek |
|---|---|
| `INVALID_JSON` | odpowiedź LLM nie jest poprawnym JSON-em |
| `SCHEMA_MISMATCH` | brak wymaganego klucza lub zły typ (wg `shared/schema/invoice.schema.json`) |
| `INVALID_DATE_FORMAT` | data różna od `null` i nie jest poprawną datą `YYYY-MM-DD` |
| `NO_LINE_ITEMS` | pusta lista `line_items` |

## 3. Walidacja biznesowa
Tolerancja: **0,01** dla wartości pozycji, **0,02** dla sum faktury (zaokrąglenia).

Brak wartości (`null`) w regule arytmetycznej = reguła nie przechodzi i zgłasza swój błąd.
Brakująca kwota nie może przepuścić faktury jako `valid`.

### Dane dokumentu
| Kod | Waga | Warunek |
|---|---|---|
| `DOCUMENT_NUMBER_MISSING` | błąd | brak numeru faktury |
| `ISSUE_DATE_MISSING` | błąd | brak daty wystawienia |
| `DUE_DATE_MISSING` | błąd | brak terminu płatności |
| `DUE_BEFORE_ISSUE` | błąd | termin płatności < data wystawienia |
| `UNSUPPORTED_CURRENCY` | błąd | waluta spoza listy: `PLN` |

### NIP
| Kod | Waga | Warunek |
|---|---|---|
| `SELLER_TAX_ID_MISSING` | błąd | brak NIP sprzedawcy |
| `SELLER_TAX_ID_FORMAT` | błąd | NIP sprzedawcy nie ma dokładnie 10 cyfr |
| `SELLER_TAX_ID_CHECKSUM` | błąd | NIP sprzedawcy ma złą cyfrę kontrolną |
| `BUYER_TAX_ID_MISSING` | błąd | brak NIP nabywcy |
| `BUYER_TAX_ID_FORMAT` | błąd | NIP nabywcy nie ma dokładnie 10 cyfr |
| `BUYER_TAX_ID_CHECKSUM` | błąd | NIP nabywcy ma złą cyfrę kontrolną |
| `SELLER_EQUALS_BUYER` | błąd | NIP sprzedawcy = NIP nabywcy |

Suma kontrolna NIP: pomnóż 9 pierwszych cyfr przez wagi `6,5,7,2,3,4,5,6,7` i zsumuj.
Reszta z dzielenia sumy przez 11 musi być równa 10. cyfrze NIP (reszta 10 → NIP zawsze nieprawidłowy).

### Kwoty: pozycje
| Kod | Waga | Warunek |
|---|---|---|
| `LINE_NET_NE_QTY_X_PRICE` | błąd | \|ilość × cena netto − wartość netto\| > 0,01 |
| `LINE_VAT_WRONG` | błąd | \|wartość netto × stawka/100 − kwota VAT\| > 0,01 |
| `LINE_GROSS_WRONG` | błąd | \|netto + VAT − brutto\| > 0,01 |
| `UNSUPPORTED_VAT_RATE` | błąd | stawka spoza {23, 8, 5, 0} |

### Kwoty: suma faktury
| Kod | Waga | Warunek |
|---|---|---|
| `LINES_SUM_NE_TOTALS` | błąd | \|Σ netto pozycji − `net_total`\| > 0,02 |
| `VAT_TOTAL_WRONG` | błąd | \|Σ VAT pozycji − `vat_total`\| > 0,02 |
| `GROSS_NE_NET_PLUS_VAT` | błąd | \|`net_total` + `vat_total` − `gross_total`\| > 0,02 |

### Duplikaty
| Kod | Waga | Warunek |
|---|---|---|
| `DUPLICATE` | błąd | w bazie istnieje faktura o tym samym numerze i NIP sprzedawcy w tym samym pipeline |

Obecnie wszystkie reguły są błędami; lista `warnings` jest zarezerwowana na przyszłe reguły.

## 4. Wynik walidacji (format wspólny)
```json
{
  "status": "valid | needs_review | failed",
  "errors":   [{"code": "DUE_BEFORE_ISSUE", "field": "due_date", "message": "..."}],
  "warnings": []
}
```

## Statusy dokumentu
`received` → `extracted` → `valid` / `needs_review` / `failed`