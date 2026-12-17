import json
from pathlib import Path

from app.extract import extract_text

DATASET = Path(__file__).resolve().parents[2] / "dataset"


def test_seller_nip_present_in_layout_b():
    text = extract_text(DATASET / "pdf" / "dev" / "inv_001.pdf")
    gt = json.loads((DATASET / "ground_truth" / "dev" / "inv_001.json").read_text(encoding="utf-8"))

    clean = text.replace(" ", "").replace("-", "")
    nip = gt["seller"]["tax_id"]
    assert nip in clean, f"Brak NIP sprzedawcy {nip} w tekście z PDF"

    