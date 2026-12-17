"""Zapis wyniku do PostgreSQL (SQLAlchemy 2.0). Te same tabele co w n8n: db/init/01_schema.sql."""
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import ForeignKey, create_engine, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")          # te same dane logowania co docker-compose

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://{u}:{p}@{h}:{port}/{d}".format(
        u=os.getenv("POSTGRES_USER"), p=os.getenv("POSTGRES_PASSWORD"),
        h=os.getenv("POSTGRES_HOST", "localhost"), port=os.getenv("POSTGRES_PORT", "5433"),
        d=os.getenv("POSTGRES_DB"),
    ),
)
engine = create_engine(DATABASE_URL)

PIPELINE = "python"


class Base(DeclarativeBase):
    pass


class InvoiceRecord(Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    pipeline: Mapped[str]
    file_name: Mapped[str]
    status: Mapped[str]
    document_number: Mapped[str | None]
    issue_date: Mapped[date | None]
    sale_date: Mapped[date | None]
    due_date: Mapped[date | None]
    currency: Mapped[str | None]
    seller_name: Mapped[str | None]
    seller_tax_id: Mapped[str | None]
    buyer_name: Mapped[str | None]
    buyer_tax_id: Mapped[str | None]
    net_total: Mapped[Decimal | None]
    vat_total: Mapped[Decimal | None]
    gross_total: Mapped[Decimal | None]
    raw_text: Mapped[str | None]
    llm_output: Mapped[dict | None] = mapped_column(JSONB)
    llm_duration_ms: Mapped[int | None]
    total_duration_ms: Mapped[int | None]
    prompt_tokens: Mapped[int | None]
    completion_tokens: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    items: Mapped[list["ItemRecord"]] = relationship(cascade="all, delete-orphan")
    errors: Mapped[list["ValidationRecord"]] = relationship(cascade="all, delete-orphan")


class ItemRecord(Base):
    __tablename__ = "invoice_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    position: Mapped[int]
    description: Mapped[str | None]
    quantity: Mapped[Decimal | None]
    unit_net: Mapped[Decimal | None]
    vat_rate: Mapped[Decimal | None]
    line_net: Mapped[Decimal | None]
    line_vat: Mapped[Decimal | None]
    line_gross: Mapped[Decimal | None]


class ValidationRecord(Base):
    __tablename__ = "validation_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    severity: Mapped[str]
    code: Mapped[str]
    field: Mapped[str | None]
    message: Mapped[str | None]


def to_decimal(v) -> Decimal | None:
    # Decimal(str(...)), nie Decimal(float): 0.1 jako float to 0.1000000000000000055...
    return None if v is None else Decimal(str(v))


def to_date(v) -> date | None:
    return None if v is None else date.fromisoformat(v)


def is_duplicate(session: Session, document_number: str | None, seller_tax_id: str | None) -> bool:
    # Brak numeru lub NIP = nie da się porównać (w SQL: NULL = NULL daje NULL, nie TRUE)
    if document_number is None or seller_tax_id is None:
        return False
    query = select(InvoiceRecord.id).where(
        InvoiceRecord.pipeline == PIPELINE,
        InvoiceRecord.document_number == document_number,
        InvoiceRecord.seller_tax_id == seller_tax_id,
    )
    return session.scalars(query).first() is not None


def save_result(session: Session, file_name: str, result: dict, meta: dict) -> InvoiceRecord:
    """Zapisuje fakturę, pozycje i błędy. Commit robi wywołujący (jedna transakcja)."""
    inv = result["invoice"] or {}
    seller, buyer = inv.get("seller") or {}, inv.get("buyer") or {}
    status, errors = result["status"], list(result["errors"])

    if is_duplicate(session, inv.get("document_number"), seller.get("tax_id")):
        errors.append({"code": "DUPLICATE", "field": "document_number",
                       "message": "Faktura o tym numerze i NIP sprzedawcy już istnieje"})
        if status == "valid":
            status = "needs_review"

    record = InvoiceRecord(
        pipeline=PIPELINE,
        file_name=file_name,
        status=status,
        document_number=inv.get("document_number"),
        issue_date=to_date(inv.get("issue_date")),
        sale_date=to_date(inv.get("sale_date")),
        due_date=to_date(inv.get("due_date")),
        currency=inv.get("currency"),
        seller_name=seller.get("name"),
        seller_tax_id=seller.get("tax_id"),
        buyer_name=buyer.get("name"),
        buyer_tax_id=buyer.get("tax_id"),
        net_total=to_decimal(inv.get("net_total")),
        vat_total=to_decimal(inv.get("vat_total")),
        gross_total=to_decimal(inv.get("gross_total")),
        **meta,
    )
    record.items = [
        ItemRecord(
            position=i,
            description=li.get("description"),
            quantity=to_decimal(li.get("quantity")),
            unit_net=to_decimal(li.get("unit_net")),
            vat_rate=to_decimal(li.get("vat_rate")),
            line_net=to_decimal(li.get("line_net")),
            line_vat=to_decimal(li.get("line_vat")),
            line_gross=to_decimal(li.get("line_gross")),
        )
        for i, li in enumerate(inv.get("line_items") or [], start=1)
    ]
    record.errors = [
        ValidationRecord(severity="error", code=e["code"], field=e["field"], message=e["message"])
        for e in errors
    ]
    session.add(record)
    session.flush()          # wysyła INSERT-y i nadaje id, ale bez commita
    return record
