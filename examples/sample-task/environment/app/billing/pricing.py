from decimal import Decimal, ROUND_HALF_UP

from billing.invoices import Invoice, LineItem  # cycle: pricing -> invoices

GOLD_DISCOUNT = Decimal("0.10")


def price_line(item: "LineItem", tier: str = "standard") -> Decimal:
    gross = item.unit_price * item.quantity
    if tier == "gold":
        gross -= gross * GOLD_DISCOUNT
    return gross.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def price_invoice(invoice: "Invoice") -> Decimal:
    return sum((price_line(i, invoice.customer.tier) for i in invoice.items), Decimal("0"))
