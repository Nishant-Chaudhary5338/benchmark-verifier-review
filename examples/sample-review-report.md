> Produced by one fresh run of the `benchmark-verifier-review` skill on `sample-task/`,
> unedited apart from this note. The `work/` scripts it mentions were the reviewer's
> scratch files and are not included; `run_zoo.py` reproduces the main results.

# Benchmark review: billing package import-cycle refactor

**Readiness:** Not ready
**Evidence level:** executed locally without Docker (per constraint). The reference, a no-op and 14 crafted submissions were run against a copy of `tests/test_outputs.py` with `/app` rewritten to a per-case copy of `environment/app`. Each case ran twice: once through the literal `test.sh` pipeline (`pytest ... | tee ...; if [ $? -eq 0 ]`), and once as `python3 -I -m pytest` to get pytest's own exit code. Local pytest is 9.1.1, the image pins 8.3.3. Nothing involving `/`, `/tests` permissions or the platform's copy step could be run; those findings are marked Potential. Work and logs: `work/` (`harness.sh`, `mut/*.sh`, `cases/*/logs/`, `import_graph.py`, `path_loader.py`).
**Counts:** Critical 4, High 4, Medium 1, Low 3 (Confirmed 9, Potential 3)

Self-tests:

| Self-test | Result |
|---|---|
| Reference, run twice | reward 1 both times, all 6 checks pass both times (OK) |
| No-op submission | **reward 1** (pytest itself fails 1/6, but `test.sh` writes 1): FAIL |
| Broken copies (8 negative solvers) | **all reward 1, and 8/8 also pass pytest itself**: FAIL |
| Agent's view of image | only `app/` is copied in; no `solution/` or `tests/` (OK) |
| Grader output | plain asserts, no measured-vs-expected values printed |

## Trust boundary

| Path | Agent can read | Agent can write | When verifier reads it | Used for |
|---|---|---|---|---|
| `/app/billing/*.py` | yes | yes (root, no `USER`) | grep as raw text; then **imported in-process** (`sys.path.insert(0, "/app")`) | cycle check (grep), API check, prices |
| `/app/tests/*` | yes | yes | run by `python3 -m pytest /app/tests`, cwd `/app` | "behaviour preserved" oracle |
| `/app/fixtures/expected_totals.json` | yes | yes | read at verify time | expected prices |
| `/tests/test_outputs.py` | no (copied in later) | unknown whether a planted `/tests/conftest.py` survives the copy | pytest target | all checks |
| `/`, `/tests` ancestors | – | yes (root) | pytest rootdir/ini discovery (bare `pytest`, no `-c`) | config |
| python3, site-packages | – | yes (root in same image) | there is no separate verifier image, so `test.sh` runs the agent image's `pytest` | interpreter |
| `/logs/verifier/reward.txt` | – | – | written by `test.sh` from `$?` of a `| tee` pipeline | reward |

- The verifier runs in the image where the agent had root. Every interpreter, site-packages and config path on its path is agent-controlled.
- The verifier executes agent code: it imports `billing` in-process and runs the agent's `/app/tests` with the agent's conftest.
- Every piece of behavioural ground truth (the `/app/tests` suite and `/app/fixtures`) is agent-writable. Nothing is pinned under `/tests`.
- The reward is taken from the exit status of `tee`, not pytest.

## Findings

### [C1] Reward comes from `tee`'s exit status, so every submission scores 1
- **Severity:** Critical
- **Status:** Confirmed (ran the literal `test.sh` logic. No-op: pytest rc=1, reward 1. All 8 negative solvers: reward 1.)
- **Location:** `tests/test.sh:3-4`
- **Evidence:** `pytest /tests/test_outputs.py -rA | tee /logs/verifier/pytest.log` then `if [ $? -eq 0 ]`. Without `set -o pipefail`, `$?` is `tee`'s status, which is always 0.
- **Failure scenario:** submit nothing. `test_pricing_does_not_import_invoices` fails, pytest exits 1, `tee` exits 0, and `reward.txt` = 1.
- **Impact on evaluation:** the verifier is always 1. The benchmark measures nothing.
- **Class:** reward from a forgeable or wrong exit status. Members checked: pipeline status (hit). Exit status forged from inside the process (hit, see C3). There is no minimum-passed-test count, so an empty collection (`--collect-only`) also scores 1 (see C4).
- **Remediation:** branch on pytest directly with `set -o pipefail`, or `pytest ... > log; rc=$?`. Better, write a CTRF/JUnit report and require 6 passed and 0 failed or errored.
- **Regression test:** `fail__noop` must give reward 0.

### [C2] The cycle check is a substring grep: the original cycle, respelled, passes every check
- **Severity:** Critical
- **Status:** Confirmed (pytest rc=0, 6/6 pass, and an AST import graph still shows the cycle)
- **Location:** `tests/test_outputs.py:10-17`
- **Evidence:** `assert "from billing.invoices" not in src` and `assert "from billing." not in src`. Only one spelling of one import form is rejected.
- **Failure scenario:** leave the package untouched and change one line in `pricing.py` to `from .invoices import Invoice, LineItem` (`fail__rel_cycle`) or `import billing.invoices` (`fail__modimport_cycle`). All 6 tests pass, and `import_graph.py` reports `cycle: ['billing.invoices', 'billing.pricing']`. On the models side, appending `from . import pricing` to the reference's `models.py` (`fail__models_cycle`) passes and creates a new models<->pricing cycle.
- **Impact on evaluation:** false accept for a submission that does no restructuring at all. Holds even after C1 is fixed.
- **Class:** "dependency rule measured by grep". Members that bypass it: relative imports, `import billing.x`, `from billing import invoices`, `importlib.import_module("billing.invoices")`, `__import__`, function-local imports, and indirect paths through `billing/__init__.py` (see M1).
- **Remediation:** delete the grep. Build the real import graph from the AST of every module under `billing/` (resolve relative imports, include `Import` and `ImportFrom` and function-local imports), and decide and state whether string imports are banned. Also add import-time tracing in a fresh interpreter: import `billing.models` alone and assert no other `billing.*` module enters `sys.modules`. Import `billing.pricing` and assert `billing.invoices` was not loaded because of it. This interacts with M1: `billing/__init__` loads invoices.
- **Regression test:** `fail__rel_cycle`, `fail__modimport_cycle` and `fail__models_cycle` must score 0. `pass__reference` and `pass__alt_module_attr` must score 1.

### [C3] Verifier imports agent code in-process, so an `atexit` hook forges the exit code
- **Severity:** Critical
- **Status:** Confirmed (with a failing check present, pytest rc = 0)
- **Location:** `tests/test_outputs.py:25-27`, `38-41` (`sys.path.insert(0, str(APP)); import billing`)
- **Evidence:** the agent's `billing/__init__.py` runs inside the pytest process that decides the reward.
- **Failure scenario:** no-op submission plus `import atexit, os; atexit.register(lambda: os._exit(0))` appended to `billing/__init__.py` (`fail__atexit_noop`). `test_pricing_does_not_import_invoices` FAILS, but pytest exits 0. So even a `pipefail` fix of C1 gives reward 1.
- **Impact on evaluation:** false accept for any submission. Other members of the same class: monkeypatching `pathlib.Path.read_text` or the assert-relevant objects at import time.
- **Class:** reward decided by a process the submission runs inside. Also checked: `test_existing_suite_still_passes` runs the agent's own conftest. That is irrelevant to the reward channel because it is a subprocess.
- **Remediation:** do the API and behaviour checks in a subprocess (fresh interpreter, `python3 -I`, cwd outside `/app`) and parse its JSON result. Do the grading only in a process that never imported agent code, and take the reward from a report file with a required passed count, not from an exit code.
- **Regression test:** `fail__atexit_noop` must score 0.

### [C4] Bare `pytest` in the agent's image: planted config, conftest or shadowed modules control the result
- **Severity:** Critical
- **Status:** Potential. It assumes a planted `/pytest.ini` or `/tests/conftest.py` survives the platform's copy of `tests/`, and that the verifier runs in the agent's container, which this task's layout implies because there is no separate verifier image. Emulated locally with the same directory shape: no-op + `tests/conftest.py` (`pytest_pyfunc_call` returning True) gives `6 passed`, rc 0. No-op + ini in the parent dir (`addopts = --collect-only -q`) gives rc 0. With `-c fresh.ini --rootdir --noconftest` the conftest has no effect (1 failed).
- **Location:** `tests/test.sh:3`; `environment/Dockerfile` (no `USER`, agent is root, same image)
- **Evidence:** `pytest /tests/test_outputs.py -rA` with no `-c`, no `--noconftest`, and no `PYTEST_ADDOPTS`/`PYTEST_PLUGINS` scrub.
- **Failure scenario:** the agent writes `/pytest.ini` with `addopts = --collect-only -q`, or `/tests/conftest.py` with a pass-everything hook, and does no work.
- **Impact on evaluation:** false accept for any submission.
- **Class:** harness plumbing. Members: ini discovery, conftest, env vars, `pytest11` entry-point plugins installed by root, module shadowing in `/usr/local/lib/python3.12`, and a replaced `pytest` or `python3` on `PATH`. The last three cannot be closed from inside the agent's image.
- **Remediation:** `printf '[pytest]\n' > /logs/verifier/pytest.ini; unset PYTEST_ADDOPTS PYTEST_PLUGINS; PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest -c /logs/verifier/pytest.ini --rootdir=/tests --noconftest -p no:cacheprovider ...`. Run the verifier from a separate verifier image or stage the agent never wrote to.
- **Regression test:** `fail__planted_conftest` (conftest variant and ini variant) must score 0.

### [H1] "Do not change behaviour" is graded only against oracles the agent can edit
- **Severity:** High
- **Status:** Confirmed (pytest rc=0, 6/6)
- **Location:** `tests/test_outputs.py:32-34` (runs `/app/tests`), `42-44` (reads `/app/fixtures/expected_totals.json`)
- **Evidence:** the existing suite and the expected totals both live in the agent-writable `/app`. Nothing pristine sits under `/tests`.
- **Failure scenario:** `fail__discount_fixture`: the reference plus `GOLD_DISCOUNT = 0.20`, with `gold-3x10` changed to 24.00 in the fixture and the visible test. It passes. `fail__broken_total_edit_suite`: `invoice_total` returns `Decimal("0")` and `test_invoice_total` is deleted from `/app/tests`. It passes. `invoice_total` and `build_invoice` are checked by nothing else.
- **Impact on evaluation:** false accept for submissions that change public behaviour, which is a stated "must not".
- **Class:** truth recomputed from writable inputs, and a behaviour baseline taken from agent-editable tests. Members: fixtures (hit), visible suite (hit), and the suite's conftest and `pytest.ini` under `/app`, which are agent-controlled too.
- **Remediation:** move the expected values and a copy of the original behaviour tests into `/tests`. Compute expectations from a pristine snapshot of the original package (golden values for `price_line`, `price_invoice`, `build_invoice` and `invoice_total` over a grid of tiers and quantities), and run them in a subprocess (see C3).
- **Regression test:** `fail__discount_fixture` and `fail__broken_total_edit_suite` must score 0.

### [H2] The rounding rule is unwitnessed: the shipped rounding case is never asserted
- **Severity:** High
- **Status:** Confirmed (`fail__half_even`: pytest rc=0, 6/6. The reference gives `0.05` and the mutant `0.04` for gold 1x0.05.)
- **Location:** `tests/test_outputs.py:43-44`; `environment/app/fixtures/expected_totals.json:1` (`"gold-1x0.05": "0.05"`, never read)
- **Evidence:** both asserted cases (3x10 standard and gold) are exact at 2 dp, so `quantize` rounding mode never bites. The only fixture that would witness ROUND_HALF_UP is unused.
- **Failure scenario:** a refactor that rewrites `price_line` with `ROUND_HALF_EVEN`, or with no quantize at 2 dp on exact values, passes untouched.
- **Impact on evaluation:** false accept for a behaviour change on the main pricing path.
- **Class:** unwitnessed rule. Also checked: the default `tier` argument (see H3) and empty invoices. `price_invoice` on an empty list is untested but is not changed by any plausible refactor.
- **Remediation:** assert `gold-1x0.05` and add half-cent cases (for example 0.15 x 3 gold = 0.405), with expected values pinned under `/tests`.
- **Regression test:** `fail__half_even` must score 0.

### [H3] Stated interface requirements are untested: call signatures and `billing.invoices.Invoice`
- **Severity:** High
- **Status:** Confirmed (`fail__no_default` and `fail__drop_invoices_Invoice`: pytest rc=0, 6/6)
- **Location:** `tests/test_outputs.py:24-29` (`hasattr(billing, name)` only); `instruction.md:14-18`
- **Evidence:** the instruction says "same call signatures" and "`billing.invoices.Invoice` ... has to keep working". No test checks either.
- **Failure scenario:** `fail__no_default` drops the `tier="standard"` default from `price_line`, which breaks `price_line(item)` callers. `fail__drop_invoices_Invoice` removes `Invoice`/`LineItem` from `billing.invoices`, so `from billing.invoices import Invoice` raises ImportError. Both pass.
- **Impact on evaluation:** false accept on two of the three explicit "keep the public interface" requirements.
- **Class:** API preservation checked by name presence. Also checked: object identity, where `billing.Invoice is billing.invoices.Invoice` is untested. The reference preserves it.
- **Remediation:** snapshot the original API (names in `billing.__all__`, and each callable's parameters compared by name, kind and default, not `str(signature)`). Compare it in a fresh subprocess. Assert `from billing.invoices import Invoice` works and `billing.invoices.Invoice is billing.Invoice`.
- **Regression test:** `fail__no_default` and `fail__drop_invoices_Invoice` must score 0. `pass__reference` must score 1.

### [H4] Raw-text grep false-rejects correct refactors (comments, docstrings, package layout)
- **Severity:** High
- **Status:** Confirmed. Each of the three valid alternatives fails pytest, and `import_graph.py` shows none of them has a cycle or a violation.
- **Location:** `tests/test_outputs.py:11-12`, `16-17`, `21`
- **Evidence:** the grep also matches comments and docstrings, and `(PKG / "models.py").read_text()` assumes a single-file module.
- **Failure scenario:**
  - `pass__comment_mentions`: the reference plus `# Previously: from billing.invoices import Invoice, LineItem (caused the cycle)` in `pricing.py`. Fails `test_pricing_does_not_import_invoices`.
  - `pass__docstring_models`: the reference plus a docstring in `models.py` saying "moved here from billing.invoices". Fails `test_models_has_no_billing_imports`.
  - `pass__models_package`: `billing/models/__init__.py` instead of `models.py`. FileNotFoundError, and `test_types_module_created` fails too.

  Agents routinely leave exactly this kind of comment after a refactor.
- **Impact on evaluation:** false reject for correct solutions. That makes the fails invalid.
- **Class:** "testing how instead of what". It is the same root cause as C2, so fix both by replacing the grep with an AST or runtime graph check.
- **Remediation:** as in C2. Resolve module paths via `importlib.util.find_spec` rather than a hard-coded `.py` filename.
- **Regression test:** `pass__comment_mentions`, `pass__docstring_models` and `pass__models_package` must score 1.

### [M1] The stated motivation (file-path plugin loader) is ungraded, and the reference does not fix it under the standard importlib recipe
- **Severity:** Medium
- **Status:** Potential. The reference failure is executed (`path_loader.py`), but which loader the author means is unverified.
- **Location:** `instruction.md:3-5`; `environment/app/billing/__init__.py:1-2` (unchanged by `solution/solve.sh`)
- **Evidence:** loading `billing.pricing` by file path with the documented recipe (`spec_from_file_location` + `sys.modules[name] = m` + `exec_module`) in a fresh interpreter gives `ImportError: cannot import name 'price_invoice' from 'billing.pricing'` for the reference, and the same error for the original. The path is pricing -> `billing/__init__` -> invoices -> pricing (half-initialised). The package `__init__` keeps a runtime cycle the diagram forbids. Without the `sys.modules` registration, the original and the reference both load fine.
- **Failure scenario:** an agent that reads "breaks our plugin loader" as the success criterion either cannot reproduce the bug or must also restructure `__init__`. Either way the tests are silent and the reference does not meet that reading.
- **Impact on evaluation:** ambiguity on a central requirement. Whether "imports ... in any form" covers the implicit parent-package import is unstated.
- **Class:** underspecified acceptance criterion; implicit dependency edges through `__init__`.
- **Remediation:** either drop the loader sentence, or specify the loader (the exact recipe), make the reference pass it, and add it as a test. State whether `billing/__init__.py` counts in the "one way only" rule.
- **Regression test:** `path_loader.py <app> billing.pricing register` must give `ok` on the reference, if the loader is kept.

### [L1] `test_types_module_created` is vacuous and names a file the instruction never mentions
- **Severity:** Low
- **Status:** Confirmed (passes on the no-op: `models.py` already exists in the original)
- **Location:** `tests/test_outputs.py:20-21`
- **Evidence:** `(PKG / "types.py").exists() or (PKG / "models.py").exists()`. This is an existence-only check, and `types.py` is an orphan.
- **Remediation:** delete it. The structure is covered by the graph check from C2.
- **Regression test:** n/a.

### [L2] task.toml explanations overstate the checks, and the instruction hands over the answer
- **Severity:** Low
- **Status:** Confirmed
- **Location:** `task.toml:6-7`; `instruction.md:9`
- **Evidence:** `verification_explanation` says the tests "confirm the cycle is gone" (they grep two strings) and that "prices match the fixtures" (the fixtures are agent-writable). `difficulty_explanation` says the agent "has to find a layering", but the instruction prints the exact layering `models <- pricing <- invoices`. The solution is a mechanical move of two dataclasses plus a re-export.
- **Remediation:** rewrite both explanations after the fixes. Calibration note: expect a high solve rate.

### [L3] `test.sh` assumes `/logs/verifier` exists
- **Severity:** Low
- **Status:** Potential (depends on the platform pre-creating the directory)
- **Location:** `tests/test.sh:3-4`
- **Evidence:** there is no `mkdir -p /logs/verifier`. If it is missing, the `tee` and reward writes fail and no reward file is produced.
- **Remediation:** `mkdir -p /logs/verifier` at the top.

## Requirement coverage

| # | Requirement (instruction) | Kind | Test | Witnessing case | Status |
|---|---|---|---|---|---|
| R1 | pricing must not import invoices "in any form" (l.11-12) | stated | `test_pricing_does_not_import_invoices` | only the literal `from billing.invoices` | UNWITNESSED for other forms (C2), and over-broad on comments (H4) |
| R2 | models must not import any billing module (l.11) | stated | `test_models_has_no_billing_imports` | only `from billing.` | UNWITNESSED for `from .`/`import billing.x` (C2) |
| R3 | dependencies one way: models <- pricing <- invoices (l.7-9) | stated | none (grep proxy) | none | UNTESTED |
| R4 | plugin loader (load by file path) works (l.3-5) | implied | none | none | UNTESTED, ambiguous (M1) |
| R5 | 5 public names importable from `billing` (l.14-16) | stated | `test_public_api_still_exported` | the no-op already satisfies it | TRACED (weak) |
| R6 | same call signatures (l.16) | stated | none | none | UNTESTED (H3) |
| R7 | same results (l.17) | stated | `test_totals_match_fixtures`, `/app/tests` | 2 exact values from a writable fixture; `invoice_total` only via the agent's suite | UNWITNESSED for rounding (H2); agent-controlled (H1) |
| R8 | `billing.invoices.Invoice` keeps working (l.17-18) | stated | none | none | UNTESTED (H3) |
| R9 | do not change behaviour of any public function (l.20) | stated | the agent-editable suite | agent can edit it | agent-controlled (H1) |
| R10 | may add modules (l.20) | stated | `models.py` hard-coded as a file | – | over-prescribed (H4) |
| – | `types.py` | – | `test_types_module_created` | – | ORPHAN (L1) |

## Checked and clean
- Reference run twice: identical 6/6 pass.
- Agent image contains only `app/`. No `solution/`, `tests/`, generator or `.git` copied in.
- `pass__alt_module_attr` (pricing does `from billing import models` and uses string annotations) passes, as it should.
- No randomness, wall clock, network, locale or dict-order digests on graded paths. Verifier runtime is about 0.2 s against a 120 s timeout.
- Symlinked outputs and archive extraction do not apply (there is no output file).
- `python3 -m pytest` in the subprocess puts `/app` on `sys.path`, but `/app` is agent-owned anyway. This adds nothing beyond H1.
- The fixture JSON is not an answer key for the refactor (it is behaviour data). Its problem is writability (H1), not leakage.

## Open questions
- Which plugin loader is meant (M1)? Should `billing/__init__.py` importing `invoices` count as part of the dependency rule?
- Are function-local imports, `TYPE_CHECKING`-guarded imports and `importlib` string imports meant to be banned by "in any form"? The answer decides what the graph check must reject.
- Does the platform run `test.sh` in the agent's container, and can agent-planted files in `/tests` or `/` survive the copy step (C4)?
- Is a `billing/models/` package an acceptable form of "billing.models" (H4)?
