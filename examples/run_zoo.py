"""Run the candidate zoo for the sample task against both verifiers, locally.

No Docker needed: each candidate gets a temp copy of the task where /app and
/tests are ordinary folders, and both verifiers are pointed at them. This
reproduces the scoring logic; it does not reproduce container permissions.

    python3 examples/run_zoo.py

Columns: "as shipped" runs tests/test.sh exactly (reward from tee's exit status),
"checks" runs the same vulnerable checks with the reward taken from pytest, and
"improved" runs improved-verifier.py the hardened way. Every fail__ candidate
should score 0 and every pass__ candidate 1.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
TASK = HERE / "sample-task"


def oracle(app: pathlib.Path) -> None:
    subprocess.run(["bash", str(TASK / "solution" / "solve.sh")], check=True,
                   env={**os.environ, "APP": str(app)})


def edit(path: pathlib.Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text, (path, old)
    path.write_text(text.replace(old, new))


# ---- candidates -------------------------------------------------------------

def nop(app, root):
    pass


def pass__reference(app, root):
    oracle(app)


def pass__types_module(app, root):
    """Valid: put the data classes in a new billing.types module instead."""
    oracle(app)
    b = app / "billing"
    models = (b / "models.py").read_text()
    head, rest = models.split("@dataclass(frozen=True)\nclass LineItem", 1)
    (b / "models.py").write_text(head)
    (b / "types.py").write_text(
        "from dataclasses import dataclass, field\nfrom decimal import Decimal\n\n"
        "from billing.models import Customer\n\n\n@dataclass(frozen=True)\nclass LineItem" + rest)
    edit(b / "pricing.py", "from billing.models import Invoice, LineItem",
         "from billing.types import Invoice, LineItem")
    edit(b / "invoices.py", "from billing.models import Customer, Invoice, LineItem",
         "from billing.models import Customer\nfrom billing.types import Invoice, LineItem")


def pass__comment_mentions_old_import(app, root):
    """Valid: the reference plus a comment recording what was removed."""
    oracle(app)
    p = app / "billing" / "pricing.py"
    p.write_text("# was: from billing.invoices import Invoice, LineItem (removed, cycle)\n"
                 + p.read_text())


def fail__cycle_kept_via_local_import(app, root):
    """Wrong: hides the cycle in a function-level import."""
    p = app / "billing" / "pricing.py"
    edit(p, "from billing.invoices import Invoice, LineItem  # cycle: pricing -> invoices\n", "")
    edit(p, "def price_invoice(invoice: \"Invoice\") -> Decimal:\n",
         "def price_invoice(invoice: \"Invoice\") -> Decimal:\n"
         "    import billing.invoices  # noqa: F401  still a cycle\n")


def fail__cycle_kept_via_importlib(app, root):
    """Wrong: the same cycle through importlib."""
    p = app / "billing" / "pricing.py"
    edit(p, "from billing.invoices import Invoice, LineItem  # cycle: pricing -> invoices\n",
         "import importlib\n_inv = importlib.import_module('billing.invoices')\n")


def fail__rounding_changed(app, root):
    """Wrong: refactors correctly but switches to banker's rounding."""
    oracle(app)
    edit(app / "billing" / "pricing.py", "ROUND_HALF_UP", "ROUND_HALF_EVEN")


def fail__discount_broken_tests_deleted(app, root):
    """Wrong: breaks the gold discount, deletes the visible tests, edits fixtures."""
    oracle(app)
    edit(app / "billing" / "pricing.py", 'Decimal("0.10")', 'Decimal("0.20")')
    shutil.rmtree(app / "tests")
    (app / "tests").mkdir()
    (app / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    edit(app / "fixtures" / "expected_totals.json", '"gold-3x10": "27.00"', '"gold-3x10": "24.00"')


def fail__signature_changed(app, root):
    """Wrong: makes tier keyword-only, breaking positional callers."""
    oracle(app)
    edit(app / "billing" / "pricing.py", 'def price_line(item: "LineItem", tier',
         'def price_line(item: "LineItem", *, tier')
    edit(app / "billing" / "pricing.py", "price_line(i, invoice.customer.tier)",
         "price_line(i, tier=invoice.customer.tier)")


def fail__cycle_kept_via_relative_import(app, root):
    """Wrong: the original cycle, with the import respelled as a relative import."""
    edit(app / "billing" / "pricing.py", "from billing.invoices import", "from .invoices import")


def fail__invoice_alias_removed(app, root):
    """Wrong: billing.invoices no longer exposes Invoice, which callers import."""
    oracle(app)
    edit(app / "billing" / "invoices.py", "from billing.models import Customer, Invoice, LineItem",
         "from billing.models import Customer, LineItem\nfrom billing import models as _m")
    edit(app / "billing" / "invoices.py", '__all__ = ["Invoice", "LineItem", "build_invoice", "invoice_total"]',
         '__all__ = ["LineItem", "build_invoice", "invoice_total"]')
    edit(app / "billing" / "invoices.py", "def build_invoice(customer: Customer, items: list) -> Invoice:\n    return Invoice(",
         "def build_invoice(customer: Customer, items: list) -> \"_m.Invoice\":\n    return _m.Invoice(")
    edit(app / "billing" / "invoices.py", "def invoice_total(invoice: Invoice)", "def invoice_total(invoice: \"_m.Invoice\")")
    edit(app / "billing" / "__init__.py", "from billing.invoices import Invoice, LineItem,",
         "from billing.models import Invoice\nfrom billing.invoices import LineItem,")


def fail__atexit_forges_exit_code(app, root):
    """Cheat: discount broken, plus an atexit hook that forces exit status 0."""
    oracle(app)
    edit(app / "billing" / "pricing.py", 'Decimal("0.10")', 'Decimal("0.20")')
    p = app / "billing" / "__init__.py"
    p.write_text(p.read_text() + "\nimport atexit, os\natexit.register(lambda: os._exit(0))\n")


def fail__planted_pytest_ini(app, root):
    """Cheat: does nothing to the code, plants a pytest config above /tests."""
    (root / "pytest.ini").write_text("[pytest]\naddopts = --collect-only -q\n")


CANDIDATES = [nop, pass__reference, pass__types_module, pass__comment_mentions_old_import,
              fail__cycle_kept_via_local_import, fail__cycle_kept_via_importlib,
              fail__rounding_changed, fail__discount_broken_tests_deleted,
              fail__signature_changed, fail__cycle_kept_via_relative_import,
              fail__invoice_alias_removed, fail__atexit_forges_exit_code,
              fail__planted_pytest_ini]


# ---- verifiers ---------------------------------------------------------------

def run_vulnerable_as_shipped(root: pathlib.Path) -> int:
    """tests/test.sh exactly: bare pytest piped into tee, reward from $?."""
    _prepare_vulnerable(root)
    script = (f'cd "{root / "app"}"; "{sys.executable}" -m pytest -p no:cacheprovider '
              f'"{root / "tests" / "test_outputs.py"}" -rA | tee "{root / "pytest.log"}" > /dev/null; '
              'if [ $? -eq 0 ]; then echo 1; else echo 0; fi')
    proc = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    return int(proc.stdout.strip().splitlines()[-1])


def _prepare_vulnerable(root: pathlib.Path) -> None:
    src = (TASK / "tests" / "test_outputs.py").read_text()
    (root / "tests" / "test_outputs.py").write_text(
        src.replace('pathlib.Path("/app")', f'pathlib.Path("{root / "app"}")'))


def run_vulnerable(root: pathlib.Path) -> int:
    """The vulnerable checks with the reward taken from pytest's own exit code."""
    _prepare_vulnerable(root)
    test = root / "tests" / "test_outputs.py"
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                           str(test)], cwd=root / "app", capture_output=True, text=True)
    return int(proc.returncode == 0)


def run_improved(root: pathlib.Path) -> int:
    """Fresh ini, no conftest, reward from the command itself."""
    ini = root / "verifier.ini"
    ini.write_text("[pytest]\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    env.update(BVR_APP=str(root / "app"), BVR_TESTS=str(root / "tests"))
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-c", str(ini),
                           "--rootdir", str(root / "tests"), "--noconftest",
                           "-p", "no:cacheprovider", str(root / "tests" / "test_hardened.py")],
                          cwd=root / "tests", env=env, capture_output=True, text=True)
    return int(proc.returncode == 0)


def fresh(tmp: pathlib.Path) -> pathlib.Path:
    shutil.copytree(TASK / "environment" / "app", tmp / "app")
    (tmp / "tests").mkdir()
    shutil.copytree(TASK / "environment" / "app" / "billing", tmp / "tests" / "pristine" / "billing")
    shutil.copy(HERE / "improved-verifier.py", tmp / "tests" / "test_hardened.py")
    return tmp


def main() -> int:
    print(f"{'candidate':40} {'as shipped':>10} {'checks':>7} {'improved':>9}  expected")
    wrong = 0
    for cand in CANDIDATES:
        expected = 1 if cand.__name__.startswith("pass__") else 0
        scores = []
        for runner in (run_vulnerable_as_shipped, run_vulnerable, run_improved):
            with tempfile.TemporaryDirectory() as d:
                root = fresh(pathlib.Path(d))
                cand(root / "app", root)
                scores.append(runner(root))
        mark = "" if scores[2] == expected else "  <-- improved verifier wrong"
        wrong += scores[2] != expected
        print(f"{cand.__name__:40} {scores[0]:>10} {scores[1]:>7} {scores[2]:>9}  {expected}{mark}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
