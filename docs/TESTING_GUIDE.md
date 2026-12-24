# Testing guide
Run `python -m pip install -e '.[dev]'`, `pytest -q`, then `pytest --cov=triage --cov-report=term-missing`. Coverage is measured by the command; no result is claimed until executed in a Python environment.
