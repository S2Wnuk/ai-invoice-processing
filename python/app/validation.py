"""Normalizacja + walidacja strukturalna i biznesowa wg shared/validation-spec.md.

Ten sam algorytm co node Validate w n8n. DUPLICATE sprawdza zapis do bazy.
"""
import json
import math
import re

from pydantic import ValidationError

from app.models import Invoice

TOL_LINE, TOL_TOTAL = 0.01, 0.02
VAT_RATES = {23, 8, 5, 0}
CURRENCIES = {"PLN"}
NIP_WEIGHTS = (6, 5, 7, 2, 3, 4, 5, 6, 7)


def error(code: str, field: str | None, message: str) -> dict:
    return {"code": code, "field": field, "message": message}


# --- 1. Normalizacja (na surowym dict, przed sprawdzaniem typów) ---

def norm_text(v):
    if not isinstance(v, str):
        return v
    t = re.sub(r"\s+", " ", v.strip())
    return t or None


def norm_nip(v):
    if not isinstance(v, str):
        return v
    t = re.sub(r"[\s-]", "", re.sub(r"^PL", "", v.strip(), flags=re.IGNORECASE))
    return t or None


def norm_money(v):
    # Zaokrąglanie "połówki w górę" jak Math.round w JS (round() w Pythonie zaokrągla do parzystej)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return math.floor(v * 100 + 0.5) / 100
    return v


def normalize(data: dict) -> dict:
    for k in ("document_number", "issue_date", "sale_date", "due_date", "currency"):
        data[k] = norm_text(data.get(k))
    for party in ("seller", "buyer"):
        p = data.get(party)
        if isinstance(p, dict):
            p["name"] = norm_text(p.get("name"))
            p["tax_id"] = norm_nip(p.get("tax_id"))
    for k in ("net_total", "vat_total", "gross_total"):
        data[k] = norm_money(data.get(k))
    for li in data.get("line_items") or []:
        if isinstance(li, dict):
            li["description"] = norm_text(li.get("description"))
            for k in ("unit_net", "line_net", "line_vat", "line_gross"):
                li[k] = norm_money(li.get(k))
    return data


# --- 2. Walidacja strukturalna (Pydantic) ---

def structural_errors(exc: ValidationError) -> list[dict]:
    errors = []
    for e in exc.errors():
        field = ".".join(str(x) for x in e["loc"])
        code = "INVALID_DATE_FORMAT" if e["type"].startswith("date") else "SCHEMA_MISMATCH"
        errors.append(error(code, field, f"Niepoprawna struktura: {field} ({e['msg']})"))
    return errors


# --- 3. Walidacja biznesowa ---

def num(v) -> float:
    return float("nan") if v is None else v      # None -> NaN -> kontrola nie przechodzi


def near(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol + 1e-9             # NaN zawsze daje False


def f2(v: float) -> str:
    return f"{v:.2f}" if math.isfinite(v) else "brak"


def check_nip(role: str, value: str | None) -> list[dict]:
    prefix, field = role.upper(), f"{role}.tax_id"
    if not value:
        return [error(f"{prefix}_TAX_ID_MISSING", field, f"Brak NIP ({role})")]
    if not re.fullmatch(r"\d{10}", value):
        return [error(f"{prefix}_TAX_ID_FORMAT", field, f"NIP {value} nie ma 10 cyfr")]
    r = sum(w * int(d) for w, d in zip(NIP_WEIGHTS, value)) % 11
    if r == 10 or r != int(value[9]):
        return [error(f"{prefix}_TAX_ID_CHECKSUM", field, f"NIP {value} ma błędną cyfrę kontrolną")]
    return []


def business_errors(inv: Invoice) -> list[dict]:
    errors = []

    # Dane dokumentu
    if not inv.document_number:
        errors.append(error("DOCUMENT_NUMBER_MISSING", "document_number", "Brak numeru faktury"))
    if not inv.issue_date:
        errors.append(error("ISSUE_DATE_MISSING", "issue_date", "Brak daty wystawienia"))
    if not inv.due_date:
        errors.append(error("DUE_DATE_MISSING", "due_date", "Brak terminu płatności"))
    elif inv.issue_date and inv.due_date < inv.issue_date:
        errors.append(error("DUE_BEFORE_ISSUE", "due_date",
                            f"Termin płatności {inv.due_date} przed datą wystawienia {inv.issue_date}"))
    if inv.currency not in CURRENCIES:
        errors.append(error("UNSUPPORTED_CURRENCY", "currency", f"Nieobsługiwana waluta: {inv.currency}"))

    # NIP
    errors += check_nip("seller", inv.seller.tax_id)
    errors += check_nip("buyer", inv.buyer.tax_id)
    if inv.seller.tax_id and inv.seller.tax_id == inv.buyer.tax_id:
        errors.append(error("SELLER_EQUALS_BUYER", "seller.tax_id", "NIP sprzedawcy jest równy NIP nabywcy"))

    # Kwoty: pozycje
    for i, li in enumerate(inv.line_items):
        f = f"line_items[{i}]"
        q, p, net = num(li.quantity), num(li.unit_net), num(li.line_net)
        rate, vat, gross = num(li.vat_rate), num(li.line_vat), num(li.line_gross)
        if not near(q * p, net, TOL_LINE):
            errors.append(error("LINE_NET_NE_QTY_X_PRICE", f, f"{q} × {f2(p)} ≠ {f2(net)}"))
        if not near(net * rate / 100, vat, TOL_LINE):
            errors.append(error("LINE_VAT_WRONG", f, f"{f2(net)} × {rate}% ≠ {f2(vat)}"))
        if not near(net + vat, gross, TOL_LINE):
            errors.append(error("LINE_GROSS_WRONG", f, f"{f2(net)} + {f2(vat)} ≠ {f2(gross)}"))
        if li.vat_rate not in VAT_RATES:
            errors.append(error("UNSUPPORTED_VAT_RATE", f, f"Stawka VAT {li.vat_rate} spoza listy"))

    # Kwoty: suma faktury
    sum_net = sum(num(li.line_net) for li in inv.line_items)
    sum_vat = sum(num(li.line_vat) for li in inv.line_items)
    nt, vt, gt = num(inv.net_total), num(inv.vat_total), num(inv.gross_total)
    if not near(sum_net, nt, TOL_TOTAL):
        errors.append(error("LINES_SUM_NE_TOTALS", "net_total", f"Suma netto pozycji {f2(sum_net)} ≠ {f2(nt)}"))
    if not near(sum_vat, vt, TOL_TOTAL):
        errors.append(error("VAT_TOTAL_WRONG", "vat_total", f"Suma VAT pozycji {f2(sum_vat)} ≠ {f2(vt)}"))
    if not near(nt + vt, gt, TOL_TOTAL):
        errors.append(error("GROSS_NE_NET_PLUS_VAT", "gross_total", f"{f2(nt)} + {f2(vt)} ≠ {f2(gt)}"))

    return errors


# --- Całość ---

def validate(llm_content: str) -> dict:
    """Przyjmuje surową odpowiedź LLM (tekst JSON), zwraca {status, invoice, errors}."""
    try:
        data = json.loads(llm_content)
    except json.JSONDecodeError as e:
        return {"status": "failed", "invoice": None, "errors": [error("INVALID_JSON", None, str(e))]}
    if not isinstance(data, dict):
        return {"status": "failed", "invoice": None,
                "errors": [error("SCHEMA_MISMATCH", None, "Odpowiedź nie jest obiektem JSON")]}

    data = normalize(data)

    try:
        # strict=True: bez cichej konwersji typów (np. "12.5" -> 12.5), jak w n8n
        inv = Invoice.model_validate_json(json.dumps(data), strict=True)
    except ValidationError as e:
        return {"status": "failed", "invoice": None, "errors": structural_errors(e)}
    if not inv.line_items:
        return {"status": "failed", "invoice": None,
                "errors": [error("NO_LINE_ITEMS", "line_items", "Pusta lista pozycji")]}

    errors = business_errors(inv)
    return {
        "status": "needs_review" if errors else "valid",
        "invoice": inv.model_dump(mode="json"),
        "errors": errors,
    }