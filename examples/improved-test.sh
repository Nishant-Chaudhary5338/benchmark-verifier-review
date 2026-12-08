#!/bin/bash
# Hardened verifier entrypoint for the sample task (pairs with improved-verifier.py).
set -uo pipefail
mkdir -p /logs/verifier
# /tests/pristine/billing is the original package, shipped with the tests and never in the agent image.
test -d /tests/pristine/billing || { echo "grader error: pristine copy missing" >&2; exit 2; }

printf '[pytest]\n' > /logs/verifier/pytest.ini        # fresh config every run; planted ini files are ignored
unset PYTEST_ADDOPTS PYTEST_PLUGINS
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1

if pytest -c /logs/verifier/pytest.ini --rootdir=/tests --noconftest -p no:cacheprovider \
     /tests/test_outputs.py -rA > /logs/verifier/pytest.log 2>&1; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
