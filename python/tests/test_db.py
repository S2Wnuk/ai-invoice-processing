import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.db import ItemRecord, engine, save_result
from app.validation import validate

DATASET = Path(__file__).resolve().parents[2] / "dataset"
META = {"raw_text": "tekst", "llm_output": {}, "llm_duration_ms": 1000,
        "total_duration_ms": 1100, "prompt_tokens": 10, "completion_tokens": 5}


@pytest.fixture
def session():
    """Sesja na prawdziwej bazie, ale wszystko cofane na koniec testu (rollback)."""
    with engine.connect() as conn:
        trans = conn.begin()
        with Session(bind=conn, join_transaction_mode="create_savepoint") as s:
            yield s
        trans.rollback()


def load(name: str) -> dict:
    """Poprawna faktura z unikalnym numerem: test nie może trafić na duplikat z prawdziwych danych."""
    data = json.loads((DATASET / "ground_truth" / "dev" / f"{name}.json").read_text(encoding="utf-8"))
    data["document_number"] = f"TEST/{uuid.uuid4()}"
    return validate(json.dumps(data))


def test_save_invoice_with_items(session):
    result = load("inv_001")
    record = save_result(session, "inv_001.pdf", result, META)

    assert record.id is not None
    assert record.status == "valid"
    items = session.query(ItemRecord).filter_by(invoice_id=record.id).all()
    assert len(items) == len(result["invoice"]["line_items"])


def test_second_save_is_duplicate(session):
    result = load("inv_001")
    save_result(session, "inv_001.pdf", result, META)
    second = save_result(session, "inv_001.pdf", result, META)

    assert second.status == "needs_review"
    assert [e.code for e in second.errors] == ["DUPLICATE"]


def test_failed_invoice_is_saved(session):
    result = validate("to nie jest json")
    record = save_result(session, "zla.pdf", result, META)

    assert record.status == "failed"
    assert record.items == []
    assert [e.code for e in record.errors] == ["INVALID_JSON"]


def test_huge_values_fit(session):
    # Regresja: inv_010 w n8n – model wpisał kwotę w vat_rate, zapis padał na NUMERIC(5,2)
    result = load("inv_001")
    result["invoice"]["line_items"][0]["vat_rate"] = 10091.0
    record = save_result(session, "inv_010.pdf", result, META)
    assert record.items[0].vat_rate == 10091
