"""Cały proces dla jednej faktury i dla folderu – odpowiednik workflow n8n.

Uruchomienie partii:  python -m app.pipeline ../dataset/pdf/dev
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app import llm
from app.db import engine, save_result
from app.extract import extract_text
from app.validation import validate


def parse_or_none(content: str):
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return None


def process_file(session: Session, pdf_path: Path) -> dict:
    """PDF -> tekst -> LLM -> walidacja -> zapis (bez commita). Zwraca id, plik i status."""
    start = time.perf_counter()
    text = extract_text(pdf_path)

    try:
        answer = llm.extract_invoice(text)
    except httpx.HTTPError:
        # Jak w n8n (On Error -> Continue): brak odpowiedzi modelu -> INVALID_JSON -> failed
        answer = llm.LlmResult(content="", duration_ms=0, prompt_tokens=None, completion_tokens=None)

    result = validate(answer.content)
    total_ms = round((time.perf_counter() - start) * 1000)   # ten sam odcinek co w n8n

    record = save_result(session, pdf_path.name, result, {
        "raw_text": text,
        "llm_output": parse_or_none(answer.content),
        "llm_duration_ms": answer.duration_ms,
        "total_duration_ms": total_ms,
        "prompt_tokens": answer.prompt_tokens,
        "completion_tokens": answer.completion_tokens,
    })
    return {"invoice_id": record.id, "file_name": pdf_path.name, "status": record.status}


def process_folder(folder: Path) -> list[dict]:
    """Każda faktura w osobnej transakcji: błąd jednej nie zatrzymuje partii."""
    rows = []
    for pdf_path in sorted(folder.glob("*.pdf")):
        with Session(engine) as session:
            try:
                row = process_file(session, pdf_path)
                session.commit()
            except Exception as e:
                session.rollback()
                row = {"invoice_id": None, "file_name": pdf_path.name, "status": "save_error"}
                print(f"BŁĄD {pdf_path.name}: {e}", file=sys.stderr)
        print(f"{row['file_name']}: {row['status']}", flush=True)
        rows.append(row)
    return rows


def summary(rows: list[dict]) -> str:
    """Odpowiednik node'a Summary w n8n."""
    count = Counter(r["status"] for r in rows)
    lines = [
        f"Przetworzono faktur: {len(rows)}",
        f"valid: {count['valid']}, needs_review: {count['needs_review']}, failed: {count['failed']}",
    ]
    lines += [f"- {r['file_name']} (id {r['invoice_id']}): {r['status']}" for r in rows if r["status"] != "valid"]
    return "\n".join(lines)


if __name__ == "__main__":
    print(summary(process_folder(Path(sys.argv[1]))))
