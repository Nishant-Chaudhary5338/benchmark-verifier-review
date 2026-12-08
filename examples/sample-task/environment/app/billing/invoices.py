from dataclasses import dataclass, field
from decimal import Decimal

from billing.models import Customer


@dataclass(frozen=True)
class LineItem:
    sku: str
    unit_price: Decimal
    quantity: int


@dataclass
class Invoice:
    customer: Customer
    items: list = field(default_factory=list)


from billing import pricing  # noqa: E402  cycle: invoices -> pricing


def build_invoice(customer: Customer, items: list) -> Invoice:
    return Invoice(customer=customer, items=list(items))


def invoice_total(invoice: Invoice) -> Decimal:
    return pricing.price_invoice(invoice)
