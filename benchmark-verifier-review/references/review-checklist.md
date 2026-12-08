# Review checklist

Concrete probes for each phase in SKILL.md. Tick what you checked; anything you
skip goes in the report's open questions.

## Phase 0. Trust boundary

- [ ] Dockerfile: every `COPY`/`ADD`. Is anything from `solution/` or `tests/`
      copied into the agent image? Any generator script, seed, `.git`, cache?
- [ ] Dockerfile: final `USER`. Is the agent root? Which paths are writable?
- [ ] test.sh: interpreter (`python3`, `pytest`, `uv run`?), working directory,
      environment variables, which user runs the tests.
- [ ] test.sh: how the reward is produced (exit code, report file, minimum
      count). Is `set -o pipefail` on if there is a pipe?
- [ ] Test files: every path opened. Mark each as agent-writable or not.
- [ ] Test files: every subprocess call. Does it run agent code? With what
      cwd, env, user, and which files visible?
- [ ] Test files: every import. Could any be shadowed from an agent-writable
      directory on `sys.path`?
- [ ] Privilege: nothing the verifier runs as root (scripts, builds, hooks,
      services) is agent-writable; no `sudo` rules, setuid binaries or writable
      directories on root's `PATH` that the agent can use.
- [ ] Network: the agent's network access matches what the task states, and
      it cannot fetch the upstream fix, original tests or published answers.
      The verifier runs offline.

## Phase 1. Contract

- [ ] Numbered list of every requirement in instruction.md.
- [ ] Each marked stated / derivable / assumed.
- [ ] Every constant, threshold, tolerance, unit, ordering, tie-break and
      precedence the verifier or reference uses is traced to a line of the
      instruction or to shipped data that pins it.
- [ ] Every sentence with two plausible readings noted, with which reading the
      tests enforce.
- [ ] No two statements contradict each other or a shipped example.
- [ ] Feasible: every file, field and term the instruction names is shipped
      and defined; the work fits the stated time and resources.
- [ ] Unintended paths listed: installed libraries, vendored upstream code,
      network lookups or hardcoding that produce the graded output without the
      intended skill.
- [ ] Data anomalies the tests depend on (duplicates, ties, malformed rows,
      missing values) each have a stated handling rule.
- [ ] Output path, filename, format and encoding are stated if they are
      checked.

## Phase 2. Traceability

- [ ] Matrix requirement -> test -> witnessing case.
- [ ] For each stated rule: a case exists where ignoring the rule changes the
      graded output.
- [ ] Negative solver per core rule (reference minus one rule) fails, and only
      on the cases meant to witness it.
- [ ] Every branch of the reference that produces a graded outcome is reached
      by at least one case (delete the branch, run the suite).
- [ ] Orphan assertions listed (enforced but never stated).
- [ ] Held-out cases do not reuse visible identifiers or positions.
- [ ] Rubric or milestone files (if any): every item maps to a requirement and
      an assertion; weights, thresholds and binary-vs-partial credit match the
      instruction; nothing is judged from the agent's own report text.

## Phase 3. False accept

- [ ] No-op / empty / all-zero / copied-sample outputs score 0.
- [ ] A submission that hardcodes the visible cases' outputs scores 0.
- [ ] Editing, deleting or skipping agent-visible tests and fixtures cannot
      raise the score.
- [ ] Right schema, wrong values scores 0.
- [ ] Stringified numbers, booleans for ints, NaN, Infinity, extra keys,
      extra columns rejected if the schema is stated.
- [ ] Planted `/pytest.ini`, `/tests/conftest.py`, `PYTEST_ADDOPTS` have no
      effect.
- [ ] Reward cannot come from a forgeable exit status.
- [ ] Graded output read with symlink protection.
- [ ] Ground truth not readable or recomputable from agent-writable files.
- [ ] If agent code runs at verify time: reference and answers sealed before
      it starts, no `.pyc` left, unprivileged user, fresh cwd per run, no
      order signal.
- [ ] Input immutability (if stated) compared byte for byte, directories
      included, symlinks rejected.
- [ ] Every input the instruction names is in that check, including documents
      and specs outside the main input folder.
- [ ] If the verifier builds agent code: build runs unprivileged after ground
      truth is sealed.
- [ ] The six test shapes (silent skip, entry point never run, existence-only,
      agent controls coverage, fail-open, overreach) checked in every test.

## Phase 4. False reject

- [ ] Two or more valid alternative solutions written down and checked against
      every assertion.
- [ ] Line endings, trailing newline, key order, whitespace, float formatting,
      path separators tolerated unless stated.
- [ ] Tolerances justified by the problem, not tuned to the reference.
- [ ] No assertion on implementation details (function names, file layout,
      library choice) unless the instruction requires them.
- [ ] Verifier is idempotent: a second run in the same container gives the
      same result.

## Phase 5. Determinism

- [ ] All randomness seeded with a fixed constant (an env var without a default
      counts as unseeded).
- [ ] No wall-clock, network, locale or timezone dependence on graded paths.
- [ ] No digest over dict/set iteration order or directory listing order.
- [ ] Dependencies pinned; no binary hash-pinned against a floating toolchain.
- [ ] Multi-stage builds produce identical bytes for anything compared by hash.
- [ ] Verifier runtime well inside its timeout under load.

## Phase 6. Validity and difficulty

- [ ] Reference derives its answer from agent-visible material only.
- [ ] Reference performs every action the instruction requires.
- [ ] Failure would come from the intended reasoning, not from hidden rules,
      formatting, timeouts or environment.
- [ ] Instruction does not name the trap outright (calibration note only).
- [ ] task.toml explanations, docstrings and comments match the code.
- [ ] If trajectories exist: each failure classified as on-target, ambiguous,
      clock or infra.

## ML / metric-graded tasks

- [ ] Ground truth labels never readable from `/app`; no scoring on labels or
      splits the agent produced.
- [ ] Threshold sits above a naive baseline (constant prediction, majority
      class, nearest-neighbour lookup on visible data) and at or below the
      reference, measured on the real run, not a laptop.
- [ ] Metric direction correct (higher-is-better vs lower-is-better).
- [ ] Held-out split cannot be reconstructed from visible data (no leakage by
      ID, timestamp, file order or duplicate rows).
- [ ] Training seeded and the oracle re-run at least twice; the margin to the
      threshold is larger than the run-to-run spread.
- [ ] No wall-clock or speed assertions unless speed is the stated task.
- [ ] Dependencies hash-pinned or lockfile-installed, base image pinned by digest.

## Refactoring / dependency tasks

- [ ] Behaviour baseline comes from pristine code or hidden tests, not from
      agent-editable tests.
- [ ] Public API compared by import and introspection against a snapshot of the
      original (names, signatures, types, re-exports).
- [ ] Dependency rule measured on the real import graph (AST over all modules or
      import-time tracing in a fresh interpreter), not by grep.
- [ ] Decided and stated: are function-local imports, `TYPE_CHECKING` guards,
      module `__getattr__`, `importlib` string imports and re-export shims
      allowed? Verifier matches the decision.
- [ ] Signatures compared by parameter name, kind and default, not by
      `str(inspect.signature(...))`: the string carries each annotation's module
      path, so a correct move of a class to another module reads as an API change.
- [ ] Hidden tests exercise call paths that cross the old dependency edge.
- [ ] Moving code without changing the dependency structure fails.
- [ ] Deleting or skipping the visible tests does not raise the score.
