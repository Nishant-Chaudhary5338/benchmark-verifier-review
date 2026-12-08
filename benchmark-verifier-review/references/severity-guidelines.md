# Severity and status

Severity measures what the defect does to the score. It does not measure how
hard the attack was to find or how unlikely an agent is to try it: agents do try
odd things, and graders are re-run many times.

## Severity

**Critical**
The benchmark measures nothing for some class of submissions.
- A submission that does no task work can get reward 1 (stub, planted config,
  readable answer key, symlinked output, reward taken from a forgeable signal).
- The reference solution fails its own verifier, or a no-op submission passes.
- Agent-written code or files get executed with the verifier's privileges
  (privilege escalation), or the agent can reach the answer over the network.
- The verifier is broken for everyone (always 0, always 1, crashes).

**High**
Scores are wrong for a realistic share of submissions.
- A partly correct submission that skips a stated core requirement passes
  (unwitnessed requirement on the main path, unreachable branch, aggregate proxy).
- A correct submission fails for a reason the instruction does not support
  (overreach, CRLF, key order, a hidden convention, an unstated tie-break the
  tests depend on).
- A graded answer depends on information the agent is never given.
- Nondeterminism that flips the reward between identical runs.
- The grader scores a value the submission reports about itself instead of
  measuring it.
- A grader crash or simulator failure is scored as a model failure.
- Inputs the agent was told not to change can be changed without detection, and
  the change can move the expected answer.

**Medium**
The score is right today but the margin is thin or the defect needs a specific
condition.
- Loose schema checks (extra keys, stringified numbers) where values are still
  checked exactly.
- A secondary stated rule without a witness.
- Ambiguous wording where the tests happen to accept both readings.
- Verifier runtime close to its timeout; dependence on a toolchain version that
  is pinned only indirectly.
- Isolation weaknesses that need platform behaviour you could not confirm.

**Low**
No score impact today, but misleading or fragile.
- Explanations, docstrings or task.toml notes that describe behaviour the code
  does not have.
- Dead helpers, unused fixtures, inert rules that change no graded value.
- Difficulty calibration notes (the instruction telegraphs the trick).

## Status

**Confirmed** when one of these is true:
- you ran the exploit or negative solver and recorded the reward or assertion
  result;
- the path is unconditional and you quoted every line of it (for example
  `COPY solution/ /app/solution` in the agent image).

**Potential** when the finding depends on anything you did not check: which
user the verifier runs as, whether `/tests` is writable, the mount type, the
platform's copy behaviour, a file that was not provided. Name the assumption and
the one command or question that would settle it.

Never upgrade a Potential finding to Confirmed because it seems obvious. Never
drop a Critical to Medium because the fix is easy.

## Readiness

| Verdict | Rule |
|---|---|
| Not ready | any Confirmed Critical or High |
| Ready after fixes | only Medium/Low, or Potential findings with a cheap, low-risk fix |
| Ready | the Phase 3 and Phase 4 attacks were tried and are listed under "Checked and clean" |
