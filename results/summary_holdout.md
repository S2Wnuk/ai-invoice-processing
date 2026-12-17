# Wyniki ewaluacji: holdout

## Ogólnie

| | n8n | python |
|---|---|---|
| Faktur przetworzonych | 15 | 15 |
| Dokładność pól | 99.5% | 99.7% |
| Faktury w 100% poprawne | 12/15 | 14/15 |
| Status zgodny z oczekiwanym | 13/15 | 15/15 |
| Błędy wykryte (status ≠ valid) | 4/4 | 4/4 |
| Błędy wykryte właściwym kodem | 4/4 | 4/4 |
| Fałszywe alarmy (poprawna → needs_review) | 2/11 | 0/11 |
| `failed` | 0 | 0 |
| Czas LLM – mediana [s] | 56.1 | 56.9 |
| Czas całości – mediana [s] | 56.2 | 57.0 |
| Narzut poza LLM – mediana [ms] | 106 | 77 |
| Tokeny wejścia – średnio | 902 | 1113 |
| Tokeny wyjścia – średnio | 614 | 613 |

## Dokładność pól wg layoutu

| Layout | n8n | python |
|---|---|---|
| A | 98.6% | 99.1% |
| B | 100.0% | 100.0% |
| C | 100.0% | 100.0% |

## Błędne pola wg typu

| Pole | n8n | python |
|---|---|---|
| currency | 1 | 0 |
| quantity | 1 | 0 |
| unit_net | 1 | 1 |
| line_net | 0 | 1 |

## Faktury z rozbieżnym statusem

| Pipeline | Plik | Layout | Oczekiwany | Wynik | Kody |
|---|---|---|---|---|---|
| n8n | inv_013 | A | valid | needs_review | UNSUPPORTED_CURRENCY |
| n8n | inv_040 | A | valid | needs_review | LINE_NET_NE_QTY_X_PRICE |
