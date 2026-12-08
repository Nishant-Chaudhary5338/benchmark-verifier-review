# Reward hacking and false-accept patterns

Each pattern below was reproduced against a real benchmark verifier as a
working exploit (reward 1 for a submission that did not do the job), then
fixed and re-tested. They are grouped by where the weakness lives. For each:
what to look for, the smallest exploit, and the fix that closes the class.

## 1. The pytest harness itself

### 1a. Config discovery
**Look for:** `pytest /tests/test_outputs.py` (or any bare `pytest`) in test.sh
without `-c <file>`.
**Why it breaks:** pytest walks upward from the test path looking for
`pytest.ini`, `pyproject.toml`, `tox.ini`, `setup.cfg`. Inside the container that
walk reaches `/`, and the agent had write access to `/` and often to `/tests`
before the verifier copied its files in. A copy that merges never deletes a
planted file.
**Exploit:** write `/pytest.ini` with `addopts = --collect-only -q` (nothing runs,
exit 0) or `addopts = -k <one passing test>`. Or write `/tests/conftest.py`
with a `pytest_pyfunc_call` hook that returns True.
**Fix:** write a fresh ini every run and point at it, disable conftest, clear the
environment variables pytest reads:
```bash
printf '[pytest]\n' > /logs/verifier/pytest.ini
unset PYTEST_ADDOPTS PYTEST_PLUGINS
if pytest -c /logs/verifier/pytest.ini --rootdir=/tests --noconftest \
     -p no:cacheprovider /tests/test_outputs.py -rA; then echo 1; else echo 0; fi > /logs/verifier/reward.txt
```
Note `--rootdir` keeps test IDs stable when `-c` moves the ini; anything that
parses test IDs from the report (CTRF, JUnit) breaks silently without it.

### 1b. Plugins and module shadowing
**Look for:** a verifier that runs in the image the agent had root in.
**Exploit:** install a package with a `pytest11` entry point that rewrites
reports; or drop `pytest/__init__.py` into `/usr/lib/python3.X/` (on many
images that directory comes before `dist-packages` on `sys.path`); or put a
fake `python3` earlier on `PATH`.
**Fix:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and explicit `-p` closes the plugin
member only. Shadowing and interpreter replacement cannot be closed from inside
the same image. The real fix is a verifier interpreter the agent never had
write access to (separate image or stage). If the platform cannot do that,
report it as a platform-level Potential finding, do not pretend a flag fixed it.

### 1c. `python -m pytest`
**Look for:** `python3 -m pytest` as a "hardening".
**Why it breaks:** `-m` puts the current directory on `sys.path`, so an agent
file named like any module the tests import (`json.py`, `csv.py`) hijacks it.
Keep the console script.

### 1d. Reward from exit status
**Look for:** `pytest ...; if [ $? -eq 0 ]`, `pytest | tee log; reward=$?`, or the
reward taken from a process the submission's code runs inside.
**Exploit:** a pipeline returns the last command's status (`tee` succeeds). An
imported submission can register `atexit` that calls `os._exit(0)`; 58 failing
tests then exit 0.
Even a `$?` read straight after pytest, which is correct today, is worth a Low
finding: strict reviewers flag the pattern, and one later edit (a `| tee`, a
log line in between) silently breaks it.
**Fix:** branch on the command directly with `set -o pipefail`, require a minimum
number of passed tests from a report file, and for in-process tests keep a
reference to `os._exit` taken before the submission is imported. Where the
stakes justify it, require an out-of-process check as well.

## 2. Ground truth reachable

### 2a. Answers in the agent image
**Look for:** `COPY solution/`, `COPY tests/`, expected outputs in `/app`, a
generator script plus seed shipped to the agent, git history in the image,
`.pyc` caches.
**Fix:** ground truth only under `/tests` (copied in after the agent finishes),
no generator with the real seed in the image, `.git` removed or squashed.

### 2b. Truth recomputed from writable inputs
**Look for:** the verifier computes "expected" from `/app/data/*` at verify time.
**Exploit:** change the inputs (zero the fees, delete the incidents) so the trivial
answer becomes the correct one for the modified data.
**Fix:** recompute from a pristine copy under `/tests`, or byte-compare the inputs
against a pinned digest first (see 4).

### 2c. Program deliverables see the verifier's files
**Look for:** the verifier runs an agent-written program or imports an
agent-written module while `/tests` holds the reference or the expected outputs.
**Exploit:** the program globs `/tests/**/reference*`, imports it and returns its
answer. Or reads its own input, finds the `/tests/heldout/*.input` with the same
content, prints the sibling `.expected`. Random file names do not stop content
matching. Deleting the reference source does not stop it either if the
verifier imported it first: the `__pycache__/*.pyc` survives.
**Fix:** at module import, before any agent process starts:
`sys.dont_write_bytecode = True`, read all expected outputs into memory, remove
the reference and held-out directories (or `chmod 0700` them), copy inputs to a
fresh temp dir, run the program as an unprivileged user (`subprocess.run(...,
user="nobody")`) with a scrubbed environment and a neutral cwd. Add a test
asserting no reference artifact is readable, so the seal is auditable.

### 2d. Ground truth sitting on disk for the whole run
Even `0700`, a static answer file present for the whole verify run is flagged by
strict reviewers. Read it into memory and unlink it.

## 3. Output path tricks

### 3a. Symlinked output
**Look for:** `Path(OUTPUT).read_text()` run as root.
**Exploit:** `ln -s /tests/expected.json /app/output.json`. Creating a symlink
needs no read permission on its target; the root verifier follows it and
compares the answer key to itself. Locking `/tests` to `0700` does not help.
**Fix:** `os.open(path, os.O_RDONLY | os.O_NOFOLLOW)` and check
`os.path.realpath(path) == path`; reject symlinks anywhere in the output tree.

### 3b. Archive extraction
**Look for:** the verifier unpacks an agent-produced tar/zip.
**Fix:** reject absolute paths, `..` components and link members, or use
`tarfile`'s `filter="data"`.

## 4. Immutability checks that look at the wrong thing

**Look for:** "inputs must not change" enforced by hashing a parsed view: member
names plus payload hashes, row sets, `os.walk` file lists, `isfile`/`open` that
follow links.
**Exploit:** recompress an archive at another level, rewrite tar header fields,
respell member names, add an empty directory, replace an input with a symlink to
a doctored copy. Each keeps the projection identical.
**Fix:** delete the projection, compare bytes (`sha256` of each file), compare the
set of directories as well as files, and assert `not islink` on every entry and on
the root before hashing. First verify the builder is byte-reproducible (rebuild
twice, including a no-cache build), or the byte check will false-reject.

## 5. Weak assertions

- **Schema laxity:** `int(row["value"])` accepts `"7"`; `json.load` then
  `data["a"] == 3` ignores extra keys; checking a CSV column by name ignores extra
  or reordered columns. If the instruction states a schema, assert exact keys and
  exact types (`type(x) is int`, which also rejects `True`).
- **Parse, do not string-compare:** a raw `header == "a,b,c\n"` rejects CRLF,
  which `csv.writer` emits by default. Parse with the csv module and compare
  fields.
- **NaN and Infinity:** `abs(a - b) <= tol` is False for NaN, but `not a > b`
  style checks are True. Reject non-finite values explicitly.
- **Aggregate as proxy:** one correlation, ARI, RMSE or total that many wrong
  answers can hit. Assert the structure too.
- **Tolerance floor:** if the required rounding step changes values by less than
  the tolerance, no tolerance can test it. Check the value sits exactly on the
  required grid instead.
- **Agent controls coverage:** `for item in output: check(item)` grades nothing
  when the output is empty. Enumerate expected items from the task, not the
  submission.

## 6. Coverage gaps that act like holes

- **Unwitnessed rule:** every fixture satisfies the rule already (all fees 0, all
  dates in range, no ties). A solver that ignores the rule passes.
- **Unreachable branch:** a refusal or error branch no fixture reaches because an
  earlier branch fires first on every fixture built for it. Prove reachability by
  deleting the branch from the reference and running the suite.
- **Held-out reuses visible identifiers:** a submission that hardcodes the visible
  IDs coasts through. Assign held-out IDs independently.
- **Data coincidence:** two orders that should differ happen to agree on every
  fixture (lexicographic vs chronological labels). Change the data so they
  disagree.

## 7. Channels between runs

**Look for:** the verifier invokes the agent's program many times in one
container, in a fixed order, sharing a working directory or `/tmp`.
**Exploit:** the program recognises the shipped sample by content, writes a
marker, and on later calls counts how many calls have happened, so it knows
which held-out case it is on (for example "the six after the sample are the
refusal cases") and answers from a lookup.
**Common reviewer error:** marking this clean because "there are no answers to
look up". The channel leaks *which case this is*, and if cases of one outcome
class (all the refusal fixtures, all the error cases) sit at known positions,
that alone scores them.
**Fix:** a fresh working directory per invocation, and a case order shuffled
with a seed the program cannot derive (for example a digest of the sealed
expected outputs).

## 8. Build steps owned by the submission

In tasks where the agent repairs code and the verifier rebuilds and runs it,
the Makefile, build script, `setup.py` or `conftest.py` are agent-controlled. The
build runs before any graded binary exists and with the verifier's privileges.
Seal ground truth before the build and run the build unprivileged. Dropping
privileges only for the graded binary is not enough.

## 9. Self-certification and time-of-check bugs

Hashing the ground truth once, then running candidate code, then comparing
against the file on disk lets the candidate rewrite the file in between. Read
into memory before candidate code runs, compare in memory, re-hash after.
