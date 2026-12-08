#!/bin/bash
cd /app
pytest /tests/test_outputs.py -rA | tee /logs/verifier/pytest.log
if [ $? -eq 0 ]; then echo 1 > /logs/verifier/reward.txt; else echo 0 > /logs/verifier/reward.txt; fi
