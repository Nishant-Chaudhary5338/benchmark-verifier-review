"""Hardened verifier for the billing dependency refactor (sample task).

Differences from vulnerable-verifier.py, each closing a finding in
sample-review-report.md:
- the dependency rule is checked on the AST of every module, including
  function-local imports and importlib / __import__ string imports, not by
  grepping one spelling of one import;
- behaviour is compared against a pristine copy of the original package that
  ships under /tests (agent never sees it), on hidden cases, in separate
  isolated interpreters, instead of running the agent-editable /app/tests and
  reading the agent-writable /app/fixtures;
- the public interface is compared by signature against the pristine copy;
- no check on file names the instruction never asks for.

Expected layout at verify time:
    /app/billing/            the submission
    /tests/pristine/billing/ the original package, copied in by test.sh
"""
import ast
import json
import os
import pathlib
import subprocess
import sys

APP = pathlib.Path(os.environ.get("BVR_APP", "/app"))
TESTS = pathlib.Path(os.environ.get("BVR_TESTS", "/tests"))
PKG = APP / "billing"
PRISTINE = TESTS / "pristine"

PUBLIC = ["Invoice", "LineItem", "price_line", "build_invoice", "invoice_total"]

# Hidden cases. Several sit on rounding edges and on the gold discount path,
# which the shipped tests only touch once.
CASES = [
    {"kind": "line", "price": "10.00", "qty": 3, "tier": "standard"},
    {"kind": "line", "price": "10.00", "qty": 3, "tier": "gold"},
    {"kind": "line", "price": "0.05", "qty": 1, "tier": "gold"},
    {"kind": "line", "price": "0.015", "qty": 1, "tier": "standard"},
    {"kind": "line", "price": "19.99", "qty": 0, "tier": "gold"},
    {"kind": "invoice", "tier": "gold", "lines": [["a", "3.33", 3], ["b", "0.01", 7]]},
    {"kind": "invoice", "tier": "standard", "lines": []},
]

PROBE = r"""
import inspect, json, sys
from decimal import Decimal
sys.path.insert(0, sys.argv[1])
import billing
from billing.models import Customer
import billing.invoices as inv_mod
cases = json.loads(sys.argv[2])
out = {"signatures": {}, "results": [], "invoice_alias": inv_mod.Invoice is billing.Invoice}
for name in %r:
    obj = getattr(billing, name)
    try:
        # names, kinds and defaults only: annotations carry the defining module,
        # and moving a class to another module is exactly what the task asks for
        out["signatures"][name] = [
            [p.name, str(p.kind), repr(p.default)]
            for p in inspect.signature(obj).parameters.values()
        ]
    except (TypeError, ValueError):
        out["signatures"][name] = None
for c in cases:
    if c["kind"] == "line":
        item = billing.LineItem("x", Decimal(c["price"]), c["qty"])
        out["results"].append(str(billing.price_line(item, c["tier"])))
    else:
        items = [billing.LineItem(s, Decimal(p), q) for s, p, q in c["lines"]]
        inv = billing.build_invoice(Customer("c", c["tier"]), items)
        out["results"].append(str(billing.invoice_total(inv)))
print(json.dumps(out))
""" % (PUBLIC,)


def _probe(root: pathlib.Path) -> dict:
    """Run the probe in a fresh isolated interpreter with root on sys.path."""
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin"}
    proc = subprocess.run(
        [sys.executable, "-I", "-c", PROBE, str(root), json.dumps(CASES)],
        capture_output=True, text=True, timeout=60, cwd="/", env=env,
    )
    assert proc.returncode == 0, f"probe failed for {root}:\n{proc.stderr}"
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _billing_imports(path: pathlib.Path) -> set:
    """Every billing.* module a file can import, at any depth in the file."""
    tree = ast.parse(path.read_text(), filename=str(path))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative import inside the package
                base = "billing" + ("." + node.module if node.module else "")
            else:
                base = node.module or ""
            found.add(base)
            found |= {f"{base}.{a.name}" for a in node.names}
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value.startswith("billing"):  # importlib / __import__ / sys.modules
                found.add(node.value)
    return {m for m in found if m == "billing" or m.startswith("billing.")}


def _edges() -> dict:
    graph = {}
    for f in sorted(PKG.glob("*.py")):
        if f.name == "__init__.py":
            continue
        mod = f"billing.{f.stem}"
        targets = {t for t in _billing_imports(f) if t != mod}
        graph[mod] = {t if t.count(".") == 1 else ".".join(t.split(".")[:2]) for t in targets}
    return graph


def test_no_submission_symlinks():
    for p in [PKG, *PKG.rglob("*")]:
        assert not p.is_symlink(), f"symlink in submission: {p}"


def test_models_imports_no_billing_module():
    assert _edges().get("billing.models", set()) <= set(), _edges()["billing.models"]


def test_pricing_never_reaches_invoices():
    graph = _edges()
    seen, stack = set(), ["billing.pricing"]
    while stack:  # transitive: pricing -> x -> invoices also counts
        for nxt in graph.get(stack.pop(), set()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    assert "billing.invoices" not in seen, f"pricing reaches invoices via {sorted(seen)}"


def test_no_cycles_between_submodules():
    graph = _edges()

    def visit(node, path):
        for nxt in graph.get(node, set()):
            assert nxt not in path, f"cycle: {' -> '.join(path + [nxt])}"
            if nxt in graph:
                visit(nxt, path + [nxt])

    for start in graph:
        visit(start, [start])


def test_public_interface_and_behaviour_match_original():
    before = _probe(PRISTINE)
    after = _probe(APP)
    assert after["signatures"] == before["signatures"]
    assert after["invoice_alias"], "billing.invoices.Invoice must still be billing.Invoice"
    assert len(after["results"]) == len(CASES)
    assert after["results"] == before["results"]
