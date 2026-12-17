"""API: wysłanie faktury PDF do przetworzenia i odczyt wyniku.

Uruchomienie:  uvicorn app.main:app --reload   (dokumentacja: http://localhost:8000/docs)
"""
import tempfile
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db import InvoiceRecord, engine
from app.pipeline import process_file

app = FastAPI(title="AI Invoice Processing", version="1.0")


def get_session():
    with Session(engine) as session:
        yield session


@app.post("/invoices", status_code=201)
def upload_invoice(file: UploadFile, session: Session = Depends(get_session)) -> dict:
    """Przyjmuje PDF, przetwarza go (tekst -> LLM -> walidacja) i zapisuje wynik."""
    name = Path(file.filename or "").name
    if not name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Oczekiwany plik PDF")

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_bytes(file.file.read())
        row = process_file(session, path)
    session.commit()
    return row


@app.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: int, session: Session = Depends(get_session)) -> dict:
    """Zwraca fakturę z pozycjami i błędami walidacji."""
    r = session.get(InvoiceRecord, invoice_id)
    if r is None:
        raise HTTPException(status_code=404, detail="Nie ma faktury o tym id")
    return {
        "id": r.id,
        "pipeline": r.pipeline,
        "file_name": r.file_name,
        "status": r.status,
        "document_number": r.document_number,
        "issue_date": r.issue_date,
        "sale_date": r.sale_date,
        "due_date": r.due_date,
        "currency": r.currency,
        "seller": {"name": r.seller_name, "tax_id": r.seller_tax_id},
        "buyer": {"name": r.buyer_name, "tax_id": r.buyer_tax_id},
        "net_total": r.net_total,
        "vat_total": r.vat_total,
        "gross_total": r.gross_total,
        "line_items": [
            {"position": i.position, "description": i.description, "quantity": i.quantity,
             "unit_net": i.unit_net, "vat_rate": i.vat_rate, "line_net": i.line_net,
             "line_vat": i.line_vat, "line_gross": i.line_gross}
            for i in sorted(r.items, key=lambda i: i.position)
        ],
        "errors": [{"code": e.code, "field": e.field, "message": e.message} for e in r.errors],
        "llm_duration_ms": r.llm_duration_ms,
        "total_duration_ms": r.total_duration_ms,
    }
