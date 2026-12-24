#!/usr/bin/env bash
set -euo pipefail
python -m pip install -e '.[dev]'
ruff check src tests
pytest --cov=triage --cov-report=term-missing
triage analyze --file samples/pytest/test_failure.log --output reports/sample.json
triage validate --file reports/sample.json
