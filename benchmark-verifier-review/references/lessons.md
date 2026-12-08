# Lessons from past reviews

Read this before every review. Entries are appended after each review (see the
learning loop in SKILL.md). Keep task names generic: describe the task type,
never paste proprietary task content.

## Standing patterns

Promoted from repeated entries. Each changes where to look first.

1. **A verifier that passed every automated gate is not evidence of isolation.**
   Tasks have been accepted with five separate reward-1 routes open. Do the
   Phase 0 table yourself.
2. **Coverage is a separate axis from difficulty.** Authors stress the hard part
   and leave the plain stated rules (a year filter, a fee column) with no case
   that exercises them. Sweep every stated rule, not only the interesting one.
3. **Fix the class, not the cited example.** A finding that comes back from a
   later review is almost always another member of a class the first fix only
   partly closed.
4. **Measure real submissions before tightening a check.** Tightening a schema
   check rejected none of five real agent outputs, but a raw string header
   compare would have rejected two of five (CRLF from `csv.writer`).
5. **Docstrings and explanations drift.** Claims like "covers every refusal
   clause" survived review because nobody re-checked them against the fixtures.
   Read each claim back against the data.

## Log

### 2026-12-08 - seed entries from earlier manual reviews
- Static JSON/CSV deliverable: stringified ints, extra inner keys and extra CSV
  columns were accepted; bare `pytest` let a planted `/pytest.ini` force reward 1.
- File-operations task with a read-only input tree: the immutability check hashed
  parsed archive members, so recompression and name respelling passed; added
  directories and symlink swaps were also invisible.
- Program deliverable run on many held-out captures: fixed run order plus a
  shared working directory let a tool count invocations and refuse the right
  cases by position; one refusal branch was unreachable by every fixture.

### 2026-12-08 - dependency-refactor sample task - hardened verifier self-test
- The hardened verifier rejected the reference: it compared `str(inspect.signature())`,
  which includes annotation module paths, and the refactor moves classes between
  modules. Caught only because the zoo had `pass__` candidates. Always run valid
  alternatives against a fix, not just the exploits.

### 2026-12-08 - skill validation on three past reviewed tasks (static, no Docker)
- Recall against the issues reviewers and fix commits found: 6/7 (archive task),
  4/5 plus a disagreement (static JSON/CSV task), 2/3 (program-deliverable task).
- Missed: an input document outside the main input folder was not in the
  immutability check. Now in Phase 3 item 8.
- Missed: tally channel judged clean because no answers were reachable; the
  channel leaks case identity, which scores outcome classes by position. Now in
  Phase 3 item 7 and the pattern library.
- Noted but not reported: reward read from `$?` with no pipe. Strict reviewers
  flag it anyway; report it as Low.
- Every run also found verified issues the original reviews had not (pythonpath
  stdlib shadowing, `.pth` exit forge, passwd uid remap, unwitnessed rules,
  ambiguous readings), each with a reproducing candidate.
