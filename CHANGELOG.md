# Changelog

## 1.0.0 - 2026-12-08

First public version.

- Seven-phase review: trust boundary, contract, requirement-to-assertion trace,
  false-accept attacks, false-reject attacks, determinism, validity and difficulty.
- Report format with severity, Confirmed vs Potential status, file:line evidence,
  exploit scenario, remediation and a regression test per finding.
- Reference files: review checklist, reward-hacking pattern library, severity
  guide, and a lessons log the skill appends to after each review.
- Worked example: a synthetic dependency-refactoring task with a vulnerable and a
  hardened verifier, and `examples/run_zoo.py`, which scores ten candidate
  submissions against both.

Changes made after testing:

- Added a note that `str(inspect.signature())` includes annotation module paths:
  the first hardened verifier rejected the reference solution because of it, and
  only the valid-alternative candidates caught it.
- Added instruction contradictions, feasibility, unintended solution paths, rubric
  alignment, hardcoded answers, test manipulation, privilege escalation and the
  network boundary as explicit checks.
- Made SKILL.md complete on its own when the `references/` folder is not present.
- Immutability checks must cover every named input, including documents outside
  the main input folder (missed on a real task).
- Tally channels: a fixed run order plus shared state is a finding even with no
  reachable answers, because it leaks which case is running (missed on a real
  task).
- A `$?` reward read is reported as Low even when there is no pipe.
- Pasted-file tests: added a one-screen severity guide and a required candidate
  zoo to the report, spelled out that valid alternatives include layout and
  comment differences (not only algorithms), and asked for every candidate to be
  run instead of reasoned about.
