"""Ewaluacja obu pipeline'ów względem ground truth.

Czyta wyniki prosto z bazy (niezależnie od kodu n8n i Pythona), porównuje każde pole
z dataset/ground_truth i zapisuje:
  results/results_<split>.csv  – wiersz na fakturę i pipeline
  results/summary_<split>.md   – tabele podsumowania

Uruchomienie (z głównego folderu):  python evaluation/evaluate.py dev
"""
import csv
import json
import os
import re
import statistics
import sys
from difflib import SequenceMatcher
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "dataset"
RESULTS = ROOT / "results"
PIPELINES = ("n8n", "python")

HEADER_FIELDS = ["document_number", "issue_date", "sale_date", "due_date", "currency",
                 "seller.name", "seller.tax_id", "buyer.name", "buyer.tax_id",
                 "net_total", "vat_total", "gross_total"]
ITEM_FIELDS = ["description", "quantity", "unit_net", "vat_rate", "line_net", "line_vat", "line_gross"]
NUMERIC = {"net_total", "vat_total", "gross_total", "quantity", "unit_net", "vat_rate",
           "line_net", "line_vat", "line_gross"}
DESCRIPTION_MIN_SIMILARITY = 0.85   # opisy pozycji bywają ucięte przy złamaniu wiersza tabeli


# --- Porównanie wartości ---

def norm_text(v) -> str | None:
    return None if v is None else re.sub(r"\s+", " ", str(v)).strip()


def same(field: str, expected, actual) -> bool:
    if expected is None or actual is None:
        return expected is None and actual is None
    if field in NUMERIC:
        return abs(float(expected) - float(actual)) < 0.005
    if field == "description":
        a, b = norm_text(expected).lower(), norm_text(actual).lower()
        return SequenceMatcher(None, a, b).ratio() >= DESCRIPTION_MIN_SIMILARITY
    return norm_text(expected) == norm_text(actual)


def compare(gt: dict, inv: dict, items: list[dict]) -> tuple[int, int, list[str]]:
    """Zwraca (poprawne, wszystkie, lista_błędnych_pól). Mianownik = pola z ground truth."""
    wrong = []
    for f in HEADER_FIELDS:
        if "." in f:
            party, key = f.split(".")
            expected = gt[party][key]
        else:
            expected = gt[f]
        if not same(f, expected, inv.get(f)):
            wrong.append(f)
    for i, gt_item in enumerate(gt["line_items"]):
        item = items[i] if i < len(items) else {}
        for f in ITEM_FIELDS:
            if not same(f, gt_item[f], item.get(f)):
                wrong.append(f"line_items[{i}].{f}")
    total = len(HEADER_FIELDS) + len(ITEM_FIELDS) * len(gt["line_items"])
    return total - len(wrong), total, wrong


# --- Dane z bazy ---

def connect():
    load_dotenv(ROOT / ".env")
    url = os.getenv("DATABASE_URL") or "postgresql+psycopg://{}:{}@{}:{}/{}".format(
        os.getenv("POSTGRES_USER"), os.getenv("POSTGRES_PASSWORD"),
        os.getenv("POSTGRES_HOST", "localhost"), os.getenv("POSTGRES_PORT", "5433"),
        os.getenv("POSTGRES_DB"))
    return create_engine(url)


def load_runs(engine) -> dict:
    """Najnowszy wynik dla każdej pary (pipeline, plik)."""
    runs = {}
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT DISTINCT ON (pipeline, file_name) *
            FROM invoices ORDER BY pipeline, file_name, created_at DESC
        """)).mappings().all()
        for r in rows:
            items = conn.execute(text(
                "SELECT * FROM invoice_items WHERE invoice_id = :id ORDER BY position"),
                {"id": r["id"]}).mappings().all()
            codes = conn.execute(text(
                "SELECT code FROM validation_results WHERE invoice_id = :id"),
                {"id": r["id"]}).scalars().all()
            inv = {f: r[f.replace(".", "_")] for f in HEADER_FIELDS}
            for f in ("issue_date", "sale_date", "due_date"):
                inv[f] = inv[f].isoformat() if inv[f] else None
            runs[(r["pipeline"], r["file_name"].removesuffix(".pdf"))] = {
                "status": r["status"], "invoice": inv, "items": [dict(i) for i in items],
                "codes": set(codes), "llm_ms": r["llm_duration_ms"], "total_ms": r["total_duration_ms"],
                "prompt_tokens": r["prompt_tokens"], "completion_tokens": r["completion_tokens"],
            }
    return runs


# --- Ewaluacja ---

def evaluate(split: str) -> list[dict]:
    manifest = [r for r in csv.DictReader(open(DATASET / "manifest.csv", encoding="utf-8"))
                if r["split"] == split]
    runs = load_runs(connect())
    rows = []
    for pipeline in PIPELINES:
        for m in manifest:
            run = runs.get((pipeline, m["file"]))
            if run is None:
                continue                      # pipeline nie przetworzył jeszcze tego pliku
            gt = json.loads((DATASET / "ground_truth" / split / f"{m['file']}.json").read_text(encoding="utf-8"))
            correct, total, wrong = compare(gt, run["invoice"], run["items"])
            is_error_case = m["case_type"] == "error"
            rows.append({
                "pipeline": pipeline, "file": m["file"], "layout": m["layout"], "case_type": m["case_type"],
                "expected_status": m["expected_status"], "status": run["status"],
                "status_ok": run["status"] == m["expected_status"],
                "defect": m["injected_defect"],
                "defect_detected": (run["status"] != "valid") if is_error_case else "",
                "defect_code_match": (m["injected_defect"] in run["codes"]) if is_error_case else "",
                "false_alarm": (run["status"] != "valid") if not is_error_case else "",
                "fields_correct": correct, "fields_total": total,
                "llm_ms": run["llm_ms"], "total_ms": run["total_ms"],
                "prompt_tokens": run["prompt_tokens"], "completion_tokens": run["completion_tokens"],
                "codes": " ".join(sorted(run["codes"])), "wrong_fields": " ".join(wrong),
            })
    return rows


# --- Raport ---

def pct(a: int, b: int) -> str:
    return f"{100 * a / b:.1f}%" if b else "–"


def summary(rows: list[dict], split: str) -> str:
    out = [f"# Wyniki ewaluacji: {split}", ""]

    out += ["## Ogólnie", "",
            "| | " + " | ".join(PIPELINES) + " |", "|---|" + "---|" * len(PIPELINES)]
    by = {p: [r for r in rows if r["pipeline"] == p] for p in PIPELINES}

    def line(label, fn):
        out.append(f"| {label} | " + " | ".join(fn(by[p]) if by[p] else "–" for p in PIPELINES) + " |")

    line("Faktur przetworzonych", lambda rs: str(len(rs)))
    line("Dokładność pól", lambda rs: pct(sum(r["fields_correct"] for r in rs), sum(r["fields_total"] for r in rs)))
    line("Faktury w 100% poprawne", lambda rs: f"{sum(r['fields_correct'] == r['fields_total'] for r in rs)}/{len(rs)}")
    line("Status zgodny z oczekiwanym", lambda rs: f"{sum(r['status_ok'] for r in rs)}/{len(rs)}")
    err = lambda rs: [r for r in rs if r["case_type"] == "error"]
    ok = lambda rs: [r for r in rs if r["case_type"] == "valid"]
    line("Błędy wykryte (status ≠ valid)", lambda rs: f"{sum(r['defect_detected'] for r in err(rs))}/{len(err(rs))}")
    line("Błędy wykryte właściwym kodem", lambda rs: f"{sum(r['defect_code_match'] for r in err(rs))}/{len(err(rs))}")
    line("Fałszywe alarmy (poprawna → needs_review)", lambda rs: f"{sum(r['false_alarm'] for r in ok(rs))}/{len(ok(rs))}")
    line("`failed`", lambda rs: str(sum(r["status"] == "failed" for r in rs)))
    line("Czas LLM – mediana [s]", lambda rs: f"{statistics.median(r['llm_ms'] for r in rs) / 1000:.1f}")
    line("Czas całości – mediana [s]", lambda rs: f"{statistics.median(r['total_ms'] for r in rs) / 1000:.1f}")
    line("Narzut poza LLM – mediana [ms]", lambda rs: f"{statistics.median(r['total_ms'] - r['llm_ms'] for r in rs):.0f}")
    line("Tokeny wejścia – średnio", lambda rs: f"{statistics.mean(r['prompt_tokens'] or 0 for r in rs):.0f}")
    line("Tokeny wyjścia – średnio", lambda rs: f"{statistics.mean(r['completion_tokens'] or 0 for r in rs):.0f}")

    out += ["", "## Dokładność pól wg layoutu", "",
            "| Layout | " + " | ".join(PIPELINES) + " |", "|---|" + "---|" * len(PIPELINES)]
    for layout in sorted({r["layout"] for r in rows}):
        cells = []
        for p in PIPELINES:
            rs = [r for r in by[p] if r["layout"] == layout]
            cells.append(pct(sum(r["fields_correct"] for r in rs), sum(r["fields_total"] for r in rs)))
        out.append(f"| {layout} | " + " | ".join(cells) + " |")

    out += ["", "## Błędne pola wg typu", "",
            "| Pole | " + " | ".join(PIPELINES) + " |", "|---|" + "---|" * len(PIPELINES)]
    for f in HEADER_FIELDS + ITEM_FIELDS:
        counts = []
        for p in PIPELINES:
            n = sum(1 for r in by[p] for w in r["wrong_fields"].split()
                    if w == f or w.endswith(f"].{f}"))
            counts.append(str(n))
        if any(c != "0" for c in counts):
            out.append(f"| {f} | " + " | ".join(counts) + " |")

    out += ["", "## Faktury z rozbieżnym statusem", "",
            "| Pipeline | Plik | Layout | Oczekiwany | Wynik | Kody |", "|---|---|---|---|---|---|"]
    for r in rows:
        if not r["status_ok"] or (r["case_type"] == "error" and not r["defect_code_match"]):
            out.append(f"| {r['pipeline']} | {r['file']} | {r['layout']} | "
                       f"{r['defect'] or 'valid'} | {r['status']} | {r['codes']} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    split = sys.argv[1] if len(sys.argv) > 1 else "dev"
    rows = evaluate(split)
    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / f"results_{split}.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = summary(rows, split)
    (RESULTS / f"summary_{split}.md").write_text(report, encoding="utf-8")
    print(report)
