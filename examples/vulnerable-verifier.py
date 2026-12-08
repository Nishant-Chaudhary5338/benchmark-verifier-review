"""Verifier for the billing dependency refactor."""
import json
import pathlib
import subprocess

APP = pathlib.Path("/app")
PKG = APP / "billing"


def test_pricing_does_not_import_invoices():
    src = (PKG / "pricing.py").read_text()
    assert "from billing.invoices" not in src


def test_models_has_no_billing_imports():
    src = (PKG / "models.py").read_text()
    assert "from billing." not in src


def test_types_module_created():
    assert (PKG / "types.py").exists() or (PKG / "models.py").exists()


def test_public_api_still_exported():
    import sys
    sys.path.insert(0, str(APP))
    import billing
    for name in ["Invoice", "LineItem", "price_line", "build_invoice", "invoice_total"]:
        assert hasattr(billing, name)


def test_existing_suite_still_passes():
    result = subprocess.run(["python3", "-m", "pytest", "-q", str(APP / "tests")], cwd=APP)
    assert result.returncode == 0


def test_totals_match_fixtures():
    import sys
    from decimal import Decimal
    sys.path.insert(0, str(APP))
    from billing import LineItem, price_line
    expected = json.loads((APP / "fixtures" / "expected_totals.json").read_text())
    assert price_line(LineItem("x", Decimal("10"), 3), "standard") == Decimal(expected["standard-3x10"])
    assert price_line(LineItem("x", Decimal("10"), 3), "gold") == Decimal(expected["gold-3x10"])
