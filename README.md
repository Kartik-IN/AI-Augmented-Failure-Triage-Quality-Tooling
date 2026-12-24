# AI-Augmented Failure Triage & Quality Tooling

A Python CLI for investigating CI, test, container and Linux failures. It produces evidence linked JSON and Markdown reports and provides test quality checks. Findings are heuristic and require human review.

## Architecture

```mermaid
flowchart LR
  A[Log or JUnit XML] --> B[Parser and rules]
  B --> C[Investigation report]
  C --> D[JSON or Markdown]
  C --> E[Optional Claude review]
  E --> F[Schema and evidence validation]
  G[Python tests] --> H[AST quality checks]
```

## Installation

Use Python 3.12 or newer. On Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
```

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
```

If a Windows sandbox temporary path causes setuptools to fail, scope `TEMP` and `TMP` to a directory within the checkout for the install command. Restore their previous values afterward.

## Usage

```bash
triage analyze-file --file samples/jenkins/missing_dependency.log --format markdown --output reports/example.md
triage analyze-file --file samples/pytest/test_failure.log --output reports/analysis.json
triage validate --file reports/analysis.json
triage quality-check --path tests --strict
triage coverage-check --file coverage.xml --threshold 80
```

Create coverage XML with `pytest --cov=triage --cov-report=xml`. Supply custom rules with `--rules configs/example-rules.yaml` or a JSON file. See the YAML subset below. The analysis command defaults to offline mode. XML input to analysis is interpreted as JUnit.

## Optional Claude review

`--mode ai --allow-external-ai` explicitly permits sending a bounded log excerpt and a deterministic report to Anthropic. Set `ANTHROPIC_API_KEY` securely in the environment and use `--model` to select a model available to your account. This can incur charges. Review the input for sensitive data before opting in. Redaction is best effort. No commands suggested by the model are executed. `--mode mock` labels an offline report for integration harnesses.

## Testing and automation

```bash
pytest --cov=triage --cov-report=term-missing
ruff check src tests
```

The Dockerfile builds a CLI image using `docker build -t failure-triage .`. Run it with a mounted sample directory and an output location mounted for writing. GitLab and Jenkins configurations run checks and archive sample reports. Docker-in-Docker requires a suitably configured GitLab runner. Runtime execution on those services requires their respective environments.

## YAML rules subset

YAML rule files accept a bare top-level list or a `rules:` key followed by list items indented two spaces. Each item starts with `- ` and has scalar fields indented two spaces beneath it, or four spaces under `rules:`. Required keys are `pattern`, `category`, `severity`, and `remediation`. Keys must be unique. Single and double quoted single-line scalars are supported without escapes. Comments begin with `#` outside quotes after whitespace. Tabs, inconsistent indentation, nested values, anchors, aliases, tags, collections, nulls and block scalars are rejected. See `configs/example-rules.yaml`.

## Security and limitations

Logs and model output are untrusted. Reports contain source excerpts and should be protected accordingly. Classification uses ordered signatures, so review results against source logs. XML evidence references refer to normalized rows for JUnit input. Claude transport is tested with mocks, and live service availability depends on the selected model and account.

## Publishing

Review the changes and run the checks above. Inspect `git status` and `git remote -v` to confirm the destination. Create a branch if desired, commit the intended files, then explicitly push with `git push -u origin <branch>`. Review the branch on GitHub before opening a pull request. Never commit `.env`, credentials, virtual environments or generated reports.
