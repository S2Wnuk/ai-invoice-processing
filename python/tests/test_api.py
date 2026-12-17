import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import llm
from app.db import engine
from app.main import app, get_session

DATASET = Path(__file__).resolve().parents[2] / "dataset"


@pytest.fixture
def client(monkeypatch):
    # Udawany LLM: zwraca ground truth inv_001 zamiast pytać model
    data = json.loads((DATASET / "ground_truth" / "dev" / "inv_001.json").read_text(encoding="utf-8"))
    data["document_number"] = f"TEST/{uuid.uuid4()}"     # unikalny: bez duplikatu z prawdziwych danych
    gt = json.dumps(data)
    monkeypatch.setattr(llm, "extract_invoice",
                        lambda text: llm.LlmResult(gt, 1000, 100, 50))

    # Baza: wszystko w transakcji cofanej na koniec testu
    with engine.connect() as conn:
        trans = conn.begin()

        def session_override():
            with Session(bind=conn, join_transaction_mode="create_savepoint") as s:
                yield s

        app.dependency_overrides[get_session] = session_override
        yield TestClient(app)
        app.dependency_overrides.clear()
        trans.rollback()


def test_upload_and_read(client):
    pdf = DATASET / "pdf" / "dev" / "inv_001.pdf"
    response = client.post("/invoices", files={"file": ("inv_001.pdf", pdf.read_bytes(), "application/pdf")})
    assert response.status_code == 201
    created = response.json()
    assert created["status"] == "valid"

    invoice = client.get(f"/invoices/{created['invoice_id']}").json()
    assert invoice["file_name"] == "inv_001.pdf"
    assert invoice["pipeline"] == "python"
    assert len(invoice["line_items"]) == 5
    assert invoice["errors"] == []


def test_not_pdf_rejected(client):
    response = client.post("/invoices", files={"file": ("faktura.txt", b"tekst", "text/plain")})
    assert response.status_code == 400


def test_missing_invoice_404(client):
    assert client.get("/invoices/999999").status_code == 404
