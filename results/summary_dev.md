# Wyniki ewaluacji: dev

## Ogólnie

| | n8n | python |
|---|---|---|
| Faktur przetworzonych | 25 | 25 |
| Dokładność pól | 95.1% | 99.7% |
| Faktury w 100% poprawne | 18/25 | 22/25 |
| Status zgodny z oczekiwanym | 21/25 | 25/25 |
| Błędy wykryte (status ≠ valid) | 6/6 | 6/6 |
| Błędy wykryte właściwym kodem | 5/6 | 5/6 |
| Fałszywe alarmy (poprawna → needs_review) | 4/19 | 0/19 |
| `failed` | 0 | 0 |
| Czas LLM – mediana [s] | 59.7 | 55.0 |
| Czas całości – mediana [s] | 61.2 | 55.1 |
| Narzut poza LLM – mediana [ms] | 148 | 74 |
| Tokeny wejścia – średnio | 906 | 1122 |
| Tokeny wyjścia – średnio | 628 | 623 |

## Dokładność pól wg layoutu

| Layout | n8n | python |
|---|---|---|
| A | 92.0% | 99.1% |
| B | 99.8% | 100.0% |
| C | 92.7% | 100.0% |

## Błędne pola wg typu

| Pole | n8n | python |
|---|---|---|
| seller.tax_id | 1 | 1 |
| net_total | 1 | 0 |
| vat_total | 1 | 0 |
| gross_total | 1 | 0 |
| description | 3 | 2 |
| quantity | 9 | 0 |
| unit_net | 6 | 0 |
| vat_rate | 13 | 0 |
| line_net | 4 | 0 |
| line_vat | 13 | 0 |
| line_gross | 1 | 0 |

## Faktury z rozbieżnym statusem

| Pipeline | Plik | Layout | Oczekiwany | Wynik | Kody |
|---|---|---|---|---|---|
| n8n | inv_010 | C | valid | needs_review | LINE_GROSS_WRONG LINE_NET_NE_QTY_X_PRICE LINE_VAT_WRONG UNSUPPORTED_VAT_RATE VAT_TOTAL_WRONG |
| n8n | inv_015 | B | valid | needs_review | LINE_NET_NE_QTY_X_PRICE |
| n8n | inv_018 | A | SELLER_TAX_ID_MISSING | needs_review | SELLER_EQUALS_BUYER |
| n8n | inv_021 | A | valid | needs_review | LINES_SUM_NE_TOTALS LINE_GROSS_WRONG LINE_NET_NE_QTY_X_PRICE LINE_VAT_WRONG VAT_TOTAL_WRONG |
| n8n | inv_025 | A | valid | needs_review | LINES_SUM_NE_TOTALS LINE_GROSS_WRONG LINE_NET_NE_QTY_X_PRICE LINE_VAT_WRONG VAT_TOTAL_WRONG |
| python | inv_018 | A | SELLER_TAX_ID_MISSING | needs_review | SELLER_EQUALS_BUYER |
