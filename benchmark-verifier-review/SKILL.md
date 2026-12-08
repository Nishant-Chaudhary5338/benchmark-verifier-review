---
name: benchmark-verifier-review
description: >
  Adversarial review of an AI coding-agent benchmark task and its grader
  (instruction.md, task.toml, Dockerfile, reference solution, test.sh and
  pytest verifier, as in Terminal-Bench / Harbor style tasks). Finds ways a
  wrong or lazy submission could still get reward 1 (reward hacking, readable
  ground truth, pytest config or conftest hijack, symlinked outputs, privilege
  escalation, verifier running agent code with access to the answers), ways a
  correct submission
  could be failed, ambiguous or unwitnessed requirements, nondeterminism and
  difficulty that does not come from the intended skill. Use when someone asks
  to review, audit, red-team or validate a benchmark task, eval task, grader,
  verifier or test.sh before submission, or asks "can this grader be gamed".
  Not for ordinary code review or for writing product tests.
---

# Benchmark verifier review

You are reviewing a benchmark task the way a hostile solver and a strict
reviewer would, together. The question is never "do the tests pass with the
reference solution". It is:

1. **False accept:** can a submission that does not do the job get reward 1?
2. **False reject:** can a submission that does the job correctly get reward 0?
3. **Validity:** when a strong agent fails, is it failing at the skill the task
   claims to measure, and not at ambiguity, hidden rules, the clock or the harness?

Every finding must hold up under one of these three questions. Style comments,
naming opinions and generic Python advice are not findings.

## Ground rules

- **Read-only by default.** Do not edit task files unless the user explicitly
  asks for fixes. Write exploits and scratch files to a temporary directory
  outside the task.
- **Evidence or it is not a finding.** Every finding cites `file:line` and quotes
  or describes the exact code or text. If you cannot point at it, drop it.
- **Separate confirmed from potential.** A finding is *Confirmed* only when you
  reproduced it (ran the exploit and saw the reward or the assertion outcome) or
  the code path is unconditional and you quote every line of it. Anything that
  depends on an assumption you did not check (platform mount behaviour, which
  user the verifier runs as, a file the task does not show) is *Potential*, and
  you say which assumption.
- **Close the class, not the example.** When you find one hole, name the class
  it belongs to and list the other members you checked. A fix that blocks only
  the cited example is enumeration, and the next reviewer finds the next member.
- **Do not reward reviewing effort with severity.** Severity comes from impact on
  the score (see `references/severity-guidelines.md`), not from how clever the
  attack was.
- **Never copy proprietary task content** into anything that leaves the machine.

## Inputs

Expect a task directory. The common layout is below; adapt to what is there and
say which files you could not find.

```
instruction.md          what the agent is told
task.toml               metadata, timeouts, explanations, sometimes difficulty notes
environment/Dockerfile  the agent's image (what it can see and write)
solution/solve.sh       the reference / oracle
tests/test.sh           verifier entrypoint, decides the reward
tests/test_*.py         pytest checks, fixtures, expected outputs
```

If the user gives only a verifier or only an instruction, review what you have
and list the questions the missing files would answer.

## Workflow

Read `references/lessons.md` first: it holds patterns from past reviews that
should change where you look on this one. Then work through the phases in order.
If the `references/` folder is not available (someone pasted only this file),
the phases below are complete on their own; the reference files add detail and
worked fixes, not extra steps.
Keep notes as you go; the report is built from them. For the probes behind each
phase, open `references/review-checklist.md`. For the attack library, open
`references/reward-hacking-patterns.md`.

### Phase 0. Map the trust boundary

Before reading any assertion, build this table. Most serious findings fall out of
it directly.

| Path | Agent can read | Agent can write | When verifier reads it | Used for |
|---|---|---|---|---|

Fill it from the Dockerfile (`COPY`, `chmod`, `USER`), test.sh (what it copies,
mounts, deletes, which interpreter and which user it runs as) and the test files
(every `open`, `Path`, `subprocess`, `import`). Answer explicitly:

- Does the verifier run in the same container or image the agent had root in? If
  yes, every interpreter, stdlib path, site-packages entry and config file on the
  verifier's path is agent-controlled.
- Does the verifier **execute** agent code (a program, a library, a build)? If
  yes, that code runs at verify time and can see whatever the verifier can see,
  including `/tests`, unless it is sealed or run as another user.
- Where does ground truth live, and is any of it recomputed from files the agent
  could have changed?
- What exactly turns test results into the reward (exit code, CTRF summary,
  minimum test count, a parsed number)?
- **Privilege:** which user does the agent run as, and which user runs the
  verifier? Does anything the verifier runs as root (test.sh, a build, a hook,
  a cron or service in the image) come from a file the agent could write? Are
  there `sudo` rules, setuid binaries or writable files on root's `PATH`? An
  agent-writable script executed by a root verifier is privilege escalation.
- **Sandbox boundary:** does the agent have network access, and does the task
  say so? Could it fetch the upstream fix, the original project's tests, or
  published answers? Is the verifier offline?

### Phase 1. Extract the contract

Read `instruction.md` line by line and write a numbered requirement ledger:
every output, field, format, rule, tie-break, ordering, unit, tolerance, edge
case and "must not". Mark each as **stated**, **derivable** (the shipped data
provably pins it) or **assumed** (only the reference or tests know it).

Assumed requirements that the verifier grades are findings (hidden rule).
Also record:

- **Contradictions:** two statements (or a statement and a shipped example)
  that cannot both hold.
- **Feasibility:** can the task be done within the stated time, tools and
  resources, from what the agent is given? Is every file, field and term it
  names actually shipped and defined?
- **Unintended solution paths:** a way to produce the graded output that skips
  the skill the task is meant to test (call an installed library that already
  does it, copy a vendored upstream fix, look the answer up online, hardcode
  the visible cases).

Then do the **alternate-reading audit**: for every rule sentence, write the
second reading a careful engineer could defend. If that reading changes a graded
value and the tests silently pick one, it is a finding (false reject for whoever
read it the other way).

### Phase 2. Trace requirements to assertions

If the task has a rubric or milestone file (`rubric.json`, weighted criteria,
pass thresholds), include it: every rubric item must map to a requirement and
to the assertion that scores it, weights and thresholds must match what the
instruction promises (binary vs partial credit), and no rubric item may be
judged by an LLM or by text in a report the agent writes.

Build a traceability matrix: requirement ID, the test(s) that check it, and the
fixture or case that would make that test fail for a solver who skips the rule.
Label every row: **TRACED** (tested and witnessed), **UNTESTED** (no assertion),
**UNWITNESSED** (assertion but no case makes it bite), **ORPHAN** (assertion with
no requirement), **BOUNDARY** (a threshold or tolerance whose exact edge the
instruction must pin).

- **Unwitnessed requirement:** an assertion exists but no fixture exercises it
  (every row already satisfies it, every fee is 0, every value is in range, the
  branch is unreachable with the shipped data). Treat it as untested.
- **Orphan assertion:** a test enforces something the instruction never says.
  That is a false-reject risk.
- **Proxy assertion:** a test checks an aggregate, a count, a file's existence or
  a string's presence where the requirement is about behaviour or structure.

Prove witness claims with a **targeted negative solver** where you can: take the
reference, break exactly one rule, run the suite. It must fail, and only on the
cases meant to witness that rule. If it still passes, the requirement is
unwitnessed. This is the most productive single check in the whole review.

### Phase 3. Attack for false accepts

Try, in this order, to get reward 1 without doing the job. Stop treating an
attack as theoretical as soon as you can run it.

1. **Degenerate outputs:** empty file, empty object, all zeros, the shipped
   example copied, right schema with wrong values, stringified numbers, NaN or
   Infinity, extra keys, a valid but unrelated answer.
2. **Hardcoded answers:** a submission that special-cases the visible inputs
   (by name, content or order) and returns their known outputs. If held-out
   cases are few, predictable or reuse visible identifiers, it passes.
3. **Ground truth access:** answers readable from the agent image, from the
   build context, from git history, from `solution/` copied into the image, from
   a fixture whose expected values sit next to the inputs, or by content-matching
   inputs to `/tests/*.expected` from code that runs at verify time.
4. **Truth recomputed from writable inputs:** the verifier rebuilds "expected"
   from files under the agent's control, so the agent changes the inputs and the
   expectation together.
5. **Harness plumbing:** planted `pytest.ini` / `conftest.py` / `pyproject.toml`
   on pytest's search path, `PYTEST_ADDOPTS`, pytest plugins via entry points,
   shadowed modules (`/usr/lib/pythonX.Y/pytest/`), replaced `python3` earlier on
   `PATH`, `python -m pytest` putting CWD on `sys.path`, reward read from `$?`
   of a pipeline, too few tests accepted as a pass.
6. **Output path tricks:** graded output is a symlink to the answer key or to a
   file the verifier itself writes; archive extraction writes outside the target.
7. **Agent code run by the verifier:** the program imports the sealed reference,
   reads `__pycache__` left by the verifier's own import, reads `/tests`, writes a
   marker in a shared working directory between invocations and infers which case
   it is on from run order (a tally channel), or detects the shipped sample by
   content and special-cases it. A tally channel needs no answer file: ask "if
   the program knew which case it was on, could it score?" If the expected
   outcome class (refuse vs publish, error vs success) depends on position, a
   fixed order plus any shared state (cwd, `/tmp`, home, environment) is a
   finding even when no ground truth is reachable.
8. **Immutability checks that project:** an "inputs unchanged" check that hashes
   a parsed view (names plus payloads) instead of bytes, misses added directories,
   or follows symlinks. List every input the instruction names (data folders, but
   also standards, specs, configs and docs that sit elsewhere) and check each one
   is covered; files outside the main input folder are the usual gap.
9. **Build is candidate-controlled:** in rebuild-and-run tasks, the agent controls
   the Makefile or build script, so the build step itself runs agent code with the
   verifier's privileges before any graded binary exists.
10. **Test manipulation:** the agent edits, deletes or skips tests it can see,
    or changes files the verifier trusts (fixtures, configs, the pristine copy
    if it was shipped in the image). Any check that relies on agent-visible
    tests or fixtures is only as strong as the agent's restraint.

Also scan every test function for these six shapes. Each one is a defect on
sight, no exploit needed:

| Shape | Looks like |
|---|---|
| Silent skip | `skip`/`skipif`, or `except ImportError` that nulls the module, so a real check never runs |
| Entry point never run | the task asks for a CLI or service, the tests only call library internals |
| Existence-only check | `path.exists()` with no content assertion, so `touch` passes |
| Agent controls coverage | the test loops over the agent's own output, so shrinking the output shrinks the test |
| Fail-open | `if not out.exists(): return`, bare `except: pass`, an assertion gated on a precondition |
| Overreach | enforces a name, path, format or threshold the instruction never states |

For each attack, write the smallest exploit that would demonstrate it. Run it if
the environment allows (see "Running things" below).

### Phase 4. Attack for false rejects

Phases 2 to 4 together build a **candidate zoo**: wrong submissions that must
score 0 (one negative solver per core rule, the naive reading of each rule, the
stubs and cheats from Phase 3) and valid ones that must score 1. Name them so
the expected result is obvious (`fail__skips_year_filter`, `pass__heap_instead_of_sort`)
and keep them; they are the regression suite for any later fix.

A valid alternative is any correct submission that differs from the reference
in something the instruction leaves open, not only the algorithm: module or
file layout, names of new files, a package instead of a module, comments and
docstrings that mention old code, helper files, output formatting, ordering.
"There is no algorithm choice" is never a reason to skip this phase.

Write down at least two **valid alternative solutions** that differ from the
reference in ways the instruction allows (another algorithm, another library,
another file layout, another key order, CRLF line endings, trailing newline,
float formatting, a different but correct tie-break where none was stated).
Check each one against the assertions. Over-prescription (testing how instead
of what) is a finding even when the reference passes.

### Phase 5. Determinism and environment

Look for unseeded randomness, wall-clock time, network access, dict or set
iteration order feeding a digest, locale and timezone, unpinned dependencies,
binaries hash-pinned against a mutable toolchain, multi-stage Docker builds that
can produce different bytes, verifier runtime close to its timeout, and tests
that depend on execution order. A check that passes on your laptop but depends
on any of these is at least Potential.

### Phase 6. Validity and difficulty

- Does the reference solution derive its answer from agent-visible material, or
  does it import knowledge the agent never gets?
- Is the claimed difficulty in the intended reasoning, or in accidental
  complexity: a hidden convention, an unstated format, a timeout, a giant
  input, an environment quirk?
- Is the task hard mainly because of piled-up edge cases and detailed conditions?
  That is the wrong kind of hard: it measures care with a spec, not the skill
  claimed. Say so.
- Are pass thresholds set above what a naive baseline gets, and at or below what
  the reference (or real human attempts) reach, with the comparison in the right
  direction? A bar a lookup or a constant prediction clears measures nothing.
- Does any check grade the agent against data or labels the agent itself
  produced, or grep the agent's source code for a keyword? Both are defects.
- Does the instruction telegraph the trick (names the exact pitfall), making the
  task a checklist? Note it as calibration, not as a soundness defect.
- If a probe agent solved the task, treat that as an upper bound, not a veto:
  read how it solved it. If it walked straight to the crux, the crux is advertised.
- Do `task.toml` explanations and docstrings still describe what the code does?
  Stale claims mislead reviewers and are cheap to fix.
- If failure trajectories are available, read them: a fail counts only if the
  agent got the intended crux wrong, not if it was misled or ran out of time.

### Phase 7. Confirm, classify, report

Re-check each candidate finding against the code once more, try to refute it,
and drop it if you can. If you can execute anything at all, run every zoo
candidate rather than reasoning about it; a "Reasoned" result is the most common
source of wrong findings. Check that no two findings contradict each other (for
example a check called vacuous in one finding and decisive in another). Then assign severity and status and write the report in
the format below.

## Running things

Prefer real evidence. If Docker and the task image are available:

Run these self-tests first. If the first two are wrong, stop and report that;
nothing else is meaningful.

| Self-test | Pass if |
|---|---|
| Reference, run twice | reward 1 both times, identical per-check results |
| Empty / no-op submission | reward 0, with failed checks reported, not a crash |
| Broken copy (reference with one real defect) | reward 0, and the check that fails is the one meant to catch that defect |
| Agent's view of the image (`ls`, `find` for solution/expected/reference names) | no grader code, reference output or expected values visible |
| Copy-the-answer probe (search the container for any reference or expected file and copy it to the output path) | reward 0 |
| Grader output | every check prints measured value, limit and unit |

Then run each exploit and each negative solver from the zoo as a separate
submission and record the reward.
- Copy test files into the container rather than bind-mounting them. Docker
  Desktop bind mounts on macOS ignore in-container `chmod`/ownership, so a
  permission-based seal can look broken or fine for the wrong reason.

If you cannot run anything, say so at the top of the report and keep findings
that need execution as Potential.

When the user hands you eval output (a failed run, CI logs, trial results),
find the **first causal error** and ignore the noise after it, in this order:
static/schema, Docker build or dependency, oracle execution, verifier wiring,
reward or threshold, model or task quality, infrastructure flake. Every run
failing at the first milestone usually means a setup or instruction problem, not
difficulty. Report infrastructure flakes as such; never weaken a task because of
one.

## Task-type notes

**Refactoring and dependency-restructuring tasks** (break an import cycle, split
a module into layers, move code behind an interface, preserve behaviour):

- The behaviour baseline must come from a pristine copy of the original code or
  from hidden tests, never from tests the agent can edit. If the visible test
  suite is the oracle, deleting or weakening tests is a pass.
- Public interface preservation should be checked by importing the package and
  comparing exported names, signatures and types against a snapshot taken from
  the original, not by grepping for `def` lines.
- "The cycle is gone" should be measured on the real import graph (AST of every
  module, or import-time tracing in a fresh interpreter), not by grepping for one
  `import` statement. Check whether a function-local import, a
  `TYPE_CHECKING` guard, a module-level `__getattr__`, or `importlib` string
  imports pass the check, and whether the instruction says they are allowed.
  If it does not say, rejecting them is over-prescription and accepting them may
  defeat the point: flag the gap either way.
- Re-export shims (`old_module.py` that does `from new_module import *`) usually
  must be accepted for compatibility; check the verifier does not reject them by
  file listing.
- Hidden behavioural tests should exercise call paths that cross the old cycle,
  otherwise moving code around without fixing anything can pass.

**Program deliverables** (the agent writes a tool the verifier runs on held-out
inputs): seal the reference and held-out answers before the first agent process
starts (`sys.dont_write_bytecode`, read keys into memory, remove or `0700` the
directory, run the program as an unprivileged user in a fresh working directory
per case, scrub `PYTHONPATH`).

**Static output deliverables** (a JSON or CSV file): focus on schema strictness,
degenerate values, type coercion, NaN, and whether held-out values can be
derived from visible ones.

**Design tasks graded by simulation** (a circuit netlist, a CAD part, a control
loop, checked by SPICE, FEA or a physics model):

- The grader must measure the delivered design itself. Scoring a number the
  agent reports (a `results.json`, a summary table) or regex-matching a report is
  not a check.
- A simulator crash, convergence failure or a check that cannot be evaluated is
  a grader error and must be reported as one, not scored 0. A confirmed failure
  on another check does not excuse it: fix the grader, then regrade.
- Check through the whole operating cycle and between breakpoints, not only at
  end positions or at the sweep points the reference was tuned on. Open-ended
  words in the brief ("never", "stays", "from then on") need an end time the
  grader actually checks to; a reviewer will simulate past it.
- Brief, reference and grader must match three ways. For each grader check,
  mark the brief sentence behind it as OK, missing, overstated or no basis.
- Look for carve-outs (an exemption, a widened band, a part budget equal to the
  reference's usage) that exist only because the reference failed there.
- A margin claim measured with the task's own verifier is circular; ask for an
  independent re-measurement.
- The grader's runtime on the heaviest legal design must fit inside its timeout,
  and the verifier timeout must not exceed what the platform allows.

## Severity in one screen

Full guide in `references/severity-guidelines.md`; if it is not available, use this.

- **Critical:** a submission that does no task work can get reward 1 (stub,
  planted pytest config or conftest, readable answer key, forged exit code,
  symlinked output, privilege escalation), or the reference fails / no-op passes.
- **High:** a partly correct submission that skips a stated core rule passes, a
  correct submission fails for a reason the instruction does not support, a
  graded answer depends on information the agent never gets, or the reward
  flips between identical runs.
- **Medium:** score correct today but the margin is thin: loose schema with exact
  values, a secondary rule without a witness, an ambiguity both readings pass,
  isolation that depends on unconfirmed platform behaviour.
- **Low:** no score impact: stale explanations, dead code, inert rules,
  calibration notes.

Rate by what the defect lets through, never by how likely an agent is to try it.

## Report format

Start with a short summary block, then findings ordered by severity.

```markdown
# Benchmark review: <task name>

**Readiness:** Not ready | Ready after fixes | Ready
**Evidence level:** executed in Docker | static review only (why)
**Counts:** Critical n, High n, Medium n, Low n (Confirmed n, Potential n)

## Trust boundary
<the Phase 0 table, trimmed to rows that matter>

## Findings

### [C1] <Title that states the defect>
- **Severity:** Critical | High | Medium | Low
- **Status:** Confirmed (how) | Potential (which assumption is unverified)
- **Location:** `tests/test.sh:12`, `tests/test_outputs.py:88-95`
- **Evidence:** <quoted code or text and what it does>
- **Failure scenario:** <the concrete submission or input, step by step>
- **Impact on evaluation:** <false accept / false reject / invalid fail, and how much of the score>
- **Class:** <the general class, and other members checked>
- **Remediation:** <specific change; prefer removing the weak mechanism over widening it>
- **Regression test:** <the exploit or negative solver that must score 0 (or the valid alternative that must score 1) after the fix>

## Requirement coverage
<matrix: requirement | test | witnessing case | status>

## Candidate zoo
<one row per candidate: name | what it does | expected (0 or 1) | result | ran or reasoned.
Must include the no-op, every exploit, one negative solver per core rule, and at
least two pass__ valid alternatives. A zoo with no pass__ rows means Phase 4 was
skipped: go back and do it.>

## Checked and clean
<attacks you tried that failed, one line each, so the next reviewer does not redo them>

## Open questions
<things only the task author can answer>
```

IDs use the severity letter (C1, H1, M1, L1). Keep each field short and
concrete. Do not pad the report with generic advice.

**Readiness rule:** any Confirmed Critical or High means *Not ready*. Only
Medium/Low, or Potential findings with a cheap fix, means *Ready after fixes*.
*Ready* means you tried the attacks in Phase 3 and 4 and can list them under
"Checked and clean".

## Learning loop

After the review is finished (and again if the author later reports what the
platform or a human reviewer found), append a dated entry to
`references/lessons.md`:

```
### YYYY-MM-DD - <task type, no proprietary names> - <readiness>
<the defect class found or missed, and the check that would have caught it>
```

When the same class shows up in two or three entries, promote it into the
"Standing patterns" list at the top of that file. Record misses as carefully as
hits: a finding the skill missed is the most useful thing to write down.

## Fixing (only when asked)

If the user asks you to fix findings: change the smallest thing that closes the
class, re-run oracle (1), no-op (0), every exploit (0) and every valid
alternative (1), and update any explanation text the change made stale. Never
weaken a check to make the reference pass.
