#!/usr/bin/env bash
set -euo pipefail
python -m pip install -e '.[dev]'
ruff check src tests
pytest --cov=triage --cov-report=term-missing
triage quality-check --path tests --strict
