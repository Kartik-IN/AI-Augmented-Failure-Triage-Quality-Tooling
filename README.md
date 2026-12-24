# AI-Augmented Failure Triage & Quality Tooling

A local dashboard and Python CLI for investigating CI, test, container and Linux failures. Both use the same evidence linked, deterministic classifier. Findings are heuristic and require human review.

## Architecture

```mermaid
flowchart LR
  A[Log or JUnit XML] --> B[Parser and rules]
  B --> C[Investigation report]
  C --> D[JSON or Markdown]
  C --> I[Local dashboard]
  C --> E[Optional Claude or DeepSeek review]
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

If `.venv` already exists and has the project installed, use its Python directly; no reinstall is needed:

```powershell
.\.venv\Scripts\triage.exe --help
```

## Local dashboard (Windows PowerShell)

From the repository root, start the dashboard:

```powershell
.\.venv\Scripts\triage.exe dashboard --port 8765
```

Open **http://127.0.0.1:8765/** in your browser. Press `Ctrl+C` in that PowerShell window to stop it. Change `--port` if 8765 is occupied. The server binds only to `127.0.0.1` and uses Python's standard library. Paste a log, upload a `.log`, `.txt`, or JUnit `.xml` file, or select a sample in the sidebar. The result shows category, severity, confidence, source line evidence and remediation. Use **JSON** or **Markdown** to download the current report; the browser creates the file locally. Logs are processed in memory and are not saved by the dashboard.

The quality cards read `coverage.xml` and `junit.xml` from the repository root when present. They also scan test source for the CLI's AST quality policy. Generate fresh artifacts with:

```powershell
New-Item -ItemType Directory -Force .tmpbuild | Out-Null
.\.venv\Scripts\python.exe -m pytest --basetemp .tmpbuild\pytest -p no:cacheprovider --cov=triage --cov-report=term-missing --cov-report=xml:coverage.xml --junitxml=junit.xml
.\.venv\Scripts\python.exe -m ruff check src tests
```

The dashboard is offline only. It never calls an AI provider. For explicitly enabled AI review, use the CLI command described below.

## Recruiter demo

Build a sample-only static site with `.\.venv\Scripts\python.exe scripts\build_demo.py`. It writes `demo-site/`, which can be previewed locally and later uploaded to a static host. The demo has no upload or external AI path. Run the tests first if you want current test and coverage cards in the build. See [Recruiter demo deployment](docs/RECRUITER_DEMO.md) for exact PowerShell commands and publishing instructions.

The static demo and offline dashboard require no environment variables. The existing `.venv` contains the Python dependencies; `.env.example` documents the optional AI CLI settings. The local `.env` is ignored by Git and is not loaded automatically.

If a Windows sandbox temporary path causes setuptools to fail, scope `TEMP` and `TMP` to a directory within the checkout for the install command. Restore their previous values afterward.

## Usage

```powershell
triage analyze-file --file samples/jenkins/missing_dependency.log --format markdown --output reports/example.md
triage analyze-file --file samples/pytest/test_failure.log --output reports/analysis.json
triage validate --file reports/analysis.json
triage quality-check --path tests --strict
triage coverage-check --file coverage.xml --threshold 80
```

Supply custom rules with `--rules configs/example-rules.yaml` or a JSON file. See the YAML subset below. The analysis command defaults to offline mode. XML input to analysis is interpreted as JUnit.

## Optional AI review

`--mode ai --allow-external-ai` explicitly permits sending a bounded log excerpt and deterministic report to the selected provider. Claude is the default provider and reads `ANTHROPIC_API_KEY`. DeepSeek reads `DEEPSEEK_API_KEY` and is selected with `--provider deepseek`. Use `--model` to override the provider's default model. Review the input for sensitive data before opting in; redaction is best effort and API usage may incur charges. No commands suggested by the model are executed. `--mode mock` labels an offline report for integration harnesses.

For DeepSeek on Windows PowerShell, set the key in the current shell and run a sample. Do not put the key in the repository or share it in chat:

```powershell
$env:DEEPSEEK_API_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "DeepSeek API key" -AsSecureString)).Password
.\.venv\Scripts\triage.exe analyze-file --file samples\disk_full.log --mode ai --provider deepseek --allow-external-ai --output reports\deepseek-analysis.json
```

The DeepSeek default is `deepseek-flash`; select another available model with `--model`. The integration uses DeepSeek's [Chat Completions API](https://api-docs.deepseek.com/api/create-chat-completion/) and [JSON output mode](https://api-docs.deepseek.com/guides/json_mode/). It is tested with mocked HTTP; no live API request is part of the test suite. `.env` is not loaded automatically.

## Testing and automation

```bash
pytest --cov=triage --cov-report=term-missing
ruff check src tests
```

The Dockerfile builds a CLI image using `docker build -t failure-triage .`. Run it with a mounted sample directory and an output location mounted for writing. GitLab and Jenkins configurations run checks and archive sample reports. Docker-in-Docker requires a suitably configured GitLab runner. Runtime execution on those services requires their respective environments.

## YAML rules subset

YAML rule files accept a bare top-level list or a `rules:` key followed by list items indented two spaces. Each item starts with `- ` and has scalar fields indented two spaces beneath it, or four spaces under `rules:`. Required keys are `pattern`, `category`, `severity`, and `remediation`. Keys must be unique. Single and double quoted single-line scalars are supported without escapes. Comments begin with `#` outside quotes after whitespace. Tabs, inconsistent indentation, nested values, anchors, aliases, tags, collections, nulls and block scalars are rejected. See `configs/example-rules.yaml`.

## Security and limitations

Logs and model output are untrusted. Reports contain source excerpts and should be protected accordingly. Classification uses ordered signatures, so review results against source logs. XML evidence references refer to normalized rows for JUnit input. AI transports are tested with mocks, and live service availability depends on the selected provider, model and account.

## Publishing

Review the changes and run the checks above. Inspect `git status` and `git remote -v` to confirm the destination. Create a branch if desired, commit the intended files, then explicitly push with `git push -u origin <branch>`. Review the branch on GitHub before opening a pull request. Never commit `.env`, credentials, virtual environments or generated reports.
