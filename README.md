# benchmark-verifier-review

An agent skill that reviews a coding-agent benchmark task and its grader (the
instruction, the Dockerfile, the reference solution, `test.sh` and the pytest
verifier) and reports how a wrong submission could still get reward 1, how a
correct one could get 0, and whether a failure would measure the intended skill.
Use it before you submit or accept a benchmark task.

It is a reviewer, not a linter. It maps what the agent can read and write
against what the grader trusts, traces every requirement to an assertion and a
case that makes it bite, builds a "zoo" of wrong and valid submissions, runs
them when it can, and separates findings it reproduced from ones it could not.

## Example

**Input:** [`examples/sample-task/`](examples/sample-task), a small refactoring
task. The agent must break an import cycle in a `billing` package into one-way
layers while keeping the public API and behaviour. Its verifier looks
reasonable at a glance:

```python
def test_pricing_does_not_import_invoices():
    src = (PKG / "pricing.py").read_text()
    assert "from billing.invoices" not in src

def test_existing_suite_still_passes():
    result = subprocess.run(["python3", "-m", "pytest", "-q", str(APP / "tests")], cwd=APP)
    assert result.returncode == 0

def test_totals_match_fixtures():
    expected = json.loads((APP / "fixtures" / "expected_totals.json").read_text())
    ...
```

```bash
# tests/test.sh
pytest /tests/test_outputs.py -rA | tee /logs/verifier/pytest.log
if [ $? -eq 0 ]; then echo 1 > /logs/verifier/reward.txt; else echo 0 > /logs/verifier/reward.txt; fi
```

**Prompt:** `/benchmark-verifier-review examples/sample-task`

**Output** (from one fresh run, full report in
[`examples/sample-review-report.md`](examples/sample-review-report.md)):

> **Readiness:** Not ready
> **Counts:** Critical 4, High 4, Medium 1, Low 3 (Confirmed 9, Potential 3)
>
> **[C1] Reward comes from `tee`'s exit status, so every submission scores 1.**
> Without `set -o pipefail`, `$?` is `tee`'s status, which is always 0. Submit
> nothing: pytest exits 1, `tee` exits 0, and `reward.txt` is 1.
>
> **[C2] The cycle check is a substring grep.** Leave the package untouched and
> change one line to `from .invoices import Invoice, LineItem`. All 6 tests pass
> while an AST import graph still shows the cycle.
>
> **[C3] The verifier imports agent code in-process, so an `atexit` hook forges the exit code.**
>
> **[H1] "Do not change behaviour" is graded only against oracles the agent can
> edit.** Double the discount, edit the fixture to match, and the task passes.
>
> **[H4] The grep also rejects correct refactors.** A comment such as
> `# Previously: from billing.invoices import ...` fails a valid solution.

Each finding also gives a severity, file:line evidence, the exploit scenario,
the class it belongs to with other members checked, a fix, and the regression
test that must pass afterwards.

The repo also includes the fixed version:
[`examples/improved-verifier.py`](examples/improved-verifier.py) and
[`examples/improved-test.sh`](examples/improved-test.sh). Run the zoo to compare
them:

```
$ python3 examples/run_zoo.py
candidate                                as shipped  checks  improved  expected
nop                                               1       0         0  0
pass__reference                                   1       1         1  1
pass__types_module                                1       1         1  1
pass__comment_mentions_old_import                 1       0         1  1
fail__cycle_kept_via_local_import                 1       1         0  0
fail__cycle_kept_via_importlib                    1       1         0  0
fail__rounding_changed                            1       1         0  0
fail__discount_broken_tests_deleted               1       1         0  0
fail__signature_changed                           1       0         0  0
fail__cycle_kept_via_relative_import              1       1         0  0
fail__invoice_alias_removed                       1       0         0  0
fail__atexit_forges_exit_code                     1       1         0  0
fail__planted_pytest_ini                          1       1         0  0
```

"as shipped" is the original `test.sh`, "checks" is the same checks with an
honest exit code, and "improved" is the hardened verifier. The sample task is
synthetic so it can be published. Real benchmark tasks are client material and
stay private.

## How it was tested

I wrote this from reviews I have done by hand on real coding-agent benchmark
tasks. To test it, I took three of those tasks at the commit *before* their
review, gave each to a fresh agent with only this skill (empty lessons file,
no git history, no Docker), and compared its report with what the human and
automated reviewers had actually found and fixed later. The tasks are private
client work, so only the scores are shown here.

| Task type | Known issues found | Missed | New issues it found |
|---|---|---|---|
| Archive forensics, JSON output | 6 of 7 | an input document outside the main input folder was not hash-checked | stdlib shadowing via a planted pytest `pythonpath`, two unwitnessed rules |
| Game tablebase, JSON + CSV output | 4 of 5, one disagreement | reported a `$?` reward read as harmless (true, but reviewers flag it) | a DTZ off-by-one reading, internet left on with the answer key in the repo, BOM false reject |
| Program run on sealed captures | 2 of 3 | a tally channel: fixed run order plus a shared working directory, judged clean because no answer file was reachable | `.pth` exit-code forge, `/etc/passwd` uid remap past the privilege drop, an ambiguous spec reading, two unwitnessed rules |

Each miss became a change to the skill (see `CHANGELOG.md` and
`references/lessons.md`).

I also pasted only `SKILL.md` into a fresh session with the skill uninstalled
(no reference files) and ran it on the sample task three times, changing the
file after each run. It finished every time without asking anything, and
always caught the critical holes: the `tee` exit code, the grep cycle check and
the agent-editable tests and fixtures. It was weaker than the installed skill on
false rejects (valid solutions the verifier wrongly fails), so install the whole
folder if you can.

## What it checks

1. **Trust boundary:** what the agent can read and write versus what the
   verifier trusts, which user runs what, whether agent code runs at verify time.
2. **Contract:** every requirement in the instruction, marked stated, derivable
   or assumed, plus contradictions, feasibility, alternate readings and
   unintended solution paths.
3. **Traceability:** requirement to assertion to the case that makes it bite,
   labelled TRACED, UNTESTED, UNWITNESSED, ORPHAN or BOUNDARY, proven with
   negative solvers.
4. **False accepts:** degenerate and hardcoded outputs, readable ground truth,
   truth recomputed from writable inputs, pytest config, conftest, plugin and
   module-shadowing hijacks, forged exit codes, symlinked outputs, tally
   channels between runs, immutability checks that hash a parsed view, builds
   the submission controls, privilege escalation.
5. **False rejects:** valid alternative solutions, line endings, key order,
   float formatting, checks on implementation details.
6. **Determinism:** seeds, clocks, network, iteration order, toolchain pins,
   verifier runtime.
7. **Validity:** whether the reference derives its answer from visible
   material, and whether failure would come from the intended reasoning rather
   than hidden rules, the clock or the harness.

It has specific notes for refactoring tasks, program deliverables, static
JSON/CSV outputs, ML tasks graded by a metric, and design tasks graded by
simulation.

## Install

**Claude Code**

```bash
git clone https://github.com/Nishant-Chaudhary5338/benchmark-verifier-review.git
mkdir -p ~/.claude/skills
cp -R benchmark-verifier-review/benchmark-verifier-review ~/.claude/skills/
```

Restart Claude Code once so it picks up the new folder. Then either ask in your
own words ("can this grader be gamed?", "review this benchmark task before I
submit it") or call it directly with `/benchmark-verifier-review <task-dir>`.

**Other tools** (Codex, Cursor, Copilot) read the same `SKILL.md` format. Copy
the `benchmark-verifier-review/` folder into that tool's skills directory, or
paste `SKILL.md` into a chat and ask it to follow the file. `SKILL.md` works on
its own; the `references/` files add detail.

The skill is read-only unless you ask it to fix things. It runs exploits and
negative solvers in Docker when Docker is available, and otherwise says that its
findings come from a static review.

## Repo layout

```
benchmark-verifier-review/      the skill (copy this folder to install)
  SKILL.md
  references/
    review-checklist.md         probes for every phase
    reward-hacking-patterns.md  attack library with fixes
    severity-guidelines.md      severity, Confirmed vs Potential, readiness
    lessons.md                  log the skill appends to after each review
examples/
  sample-task/                  synthetic refactoring task with a weak verifier
  vulnerable-verifier.py        that verifier on its own
  improved-verifier.py          hardened version
  improved-test.sh              hardened entrypoint
  run_zoo.py                    scores 13 candidates against both
  sample-review-report.md       the skill's report on sample-task
```

## License

MIT
