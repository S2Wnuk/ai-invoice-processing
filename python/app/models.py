from datetime import date
from pydantic import BaseModel, ConfigDict


class Strict(BaseModel):
    # Nieznany klucz od LLM = błąd (odpowiednik additionalProperties: false w schemacie JSON)
    model_config = ConfigDict(extra="forbid")


class Party(Strict):
    name: str | None
    tax_id: str | None


class LineItem(Strict):
    description: str | None
    quantity: float | None
    unit_net: float | None
    vat_rate: float | None
    line_net: float | None
    line_vat: float | None
    line_gross: float | None


class Invoice(Strict):
    document_number: str | None
    issue_date: date | None
    sale_date: date | None
    due_date: date | None
    currency: str | None
    seller: Party
    buyer: Party
    line_items: list[LineItem]
    net_total: float | None
    vat_total: float | None
    gross_total: float | None