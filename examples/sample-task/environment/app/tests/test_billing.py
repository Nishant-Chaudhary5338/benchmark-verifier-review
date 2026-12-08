from decimal import Decimal

from billing import LineItem, build_invoice, invoice_total, price_line
from billing.models import Customer


def test_gold_discount():
    assert price_line(LineItem("a", Decimal("10.00"), 3), "gold") == Decimal("27.00")


def test_invoice_total():
    inv = build_invoice(Customer("c1", "standard"), [LineItem("a", Decimal("2.50"), 2)])
    assert invoice_total(inv) == Decimal("5.00")
