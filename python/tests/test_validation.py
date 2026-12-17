import copy
import csv
import json
from pathlib import Path

import pytest

from app.validation import validate

DATASET = Path(__file__).resolve().parents[2] / "dataset"
MANIFEST = list(csv.DictReader(open(DATASET / "manifest.csv", encoding="utf-8")))


def load_gt(row: dict) -> dict:
    path = DATASET / "ground_truth" / row["split"] / f"{row['file']}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def codes(result: dict) -> list[str]:
    return [e["code"] for e in result["errors"]]


@pytest.fixture
def good() -> dict:
    """Poprawna faktura (inv_001) jako dict, do psucia w testach."""
    return copy.deepcopy(load_gt(MANIFEST[0]))


# --- 1. Cały zbiór: ground truth daje oczekiwany status i kod błędu ---

@pytest.mark.parametrize("row", MANIFEST, ids=[r["file"] for r in MANIFEST])
def test_ground_truth(row):
    result = validate(json.dumps(load_gt(row)))
    assert result["status"] == row["expected_status"]
    if row["injected_defect"]:
        assert row["injected_defect"] in codes(result)
    else:
        assert result["errors"] == []


# --- 2. Walidacja strukturalna -> failed ---

def test_invalid_json():
    result = validate("to nie jest json")
    assert result["status"] == "failed"
    assert codes(result) == ["INVALID_JSON"]


def test_invalid_date(good):
    good["issue_date"] = "2026-13-45"
    result = validate(json.dumps(good))
    assert result["status"] == "failed"
    assert codes(result) == ["INVALID_DATE_FORMAT"]


def test_amount_as_string_is_schema_error(good):
    good["net_total"] = "1234.56"
    assert codes(validate(json.dumps(good))) == ["SCHEMA_MISMATCH"]


# --- 3. Normalizacja ---

def test_nip_normalized(good):
    nip = good["seller"]["tax_id"]
    good["seller"]["tax_id"] = f"PL {nip[:3]}-{nip[3:6]}-{nip[6:8]}-{nip[8:]}"
    result = validate(json.dumps(good))
    assert result["status"] == "valid"
    assert result["invoice"]["seller"]["tax_id"] == nip


# --- 4. Walidacja biznesowa ---

def test_seller_equals_buyer(good):
    # Halucynacja z inv_018: model wpisuje NIP nabywcy w miejsce brakującego NIP sprzedawcy
    good["seller"]["tax_id"] = good["buyer"]["tax_id"]
    assert codes(validate(json.dumps(good))) == ["SELLER_EQUALS_BUYER"]


def test_missing_amount_fails_rule(good):
    good["gross_total"] = None
    result = validate(json.dumps(good))
    assert result["status"] == "needs_review"
    assert codes(result) == ["GROSS_NE_NET_PLUS_VAT"]


def test_rounding_within_tolerance(good):
    good["net_total"] = round(good["net_total"] + 0.01, 2)   # 1 grosz różnicy
    good["gross_total"] = round(good["gross_total"] + 0.01, 2)
    assert validate(json.dumps(good))["status"] == "valid"


def test_due_before_issue(good):
    good["due_date"] = "2026-01-01"
    good["issue_date"] = "2026-02-01"
    result = validate(json.dumps(good))
    assert result["status"] == "needs_review"
    assert codes(result) == ["DUE_BEFORE_ISSUE"]


def test_buyer_nip_checksum(good):
    nip = good["buyer"]["tax_id"]
    good["buyer"]["tax_id"] = nip[:9] + str((int(nip[9]) + 1) % 10)  # zła cyfra kontrolna
    result = validate(json.dumps(good))
    assert result["status"] == "needs_review"
    assert codes(result) == ["BUYER_TAX_ID_CHECKSUM"]