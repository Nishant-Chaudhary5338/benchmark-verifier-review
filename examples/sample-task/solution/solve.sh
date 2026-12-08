#!/bin/bash
# Reference: move the data types into billing.models, make pricing depend only on
# models, and keep billing.invoices.Invoice as a re-export.
set -e
cd "${APP:-/app}/billing"
cat > models.py <<'PY'
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class Customer:
    id: str
    tier: str  # "standard" or "gold"


@dataclass(frozen=True)
class LineItem:
    sku: str
    unit_price: Decimal
    quantity: int


@dataclass
class Invoice:
    customer: Customer
    items: list = field(default_factory=list)
PY
python3 - <<'PY2'
import pathlib, re
p = pathlib.Path("pricing.py")
p.write_text(re.sub(r"^from billing\.invoices import Invoice, LineItem.*$",
                    "from billing.models import Invoice, LineItem", p.read_text(), flags=re.M))
PY2
cat > invoices.py <<'PY'
from decimal import Decimal

from billing.models import Customer, Invoice, LineItem
from billing.pricing import price_invoice

__all__ = ["Invoice", "LineItem", "build_invoice", "invoice_total"]


def build_invoice(customer: Customer, items: list) -> Invoice:
    return Invoice(customer=customer, items=list(items))


def invoice_total(invoice: Invoice) -> Decimal:
    return price_invoice(invoice)
PY
