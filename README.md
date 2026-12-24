# Failure Triage

A DeepSeek-powered failure log investigator for CI, Python tests, containers, and system failures. Visitors can paste or upload a text log, review cited evidence and remediation, and download JSON or Markdown. The dashboard also shows local test and coverage artifacts when present. All classification and recommendations come from DeepSeek; the application verifies the response shape and that cited line numbers exist.

## Run locally on Windows PowerShell

Requires Python 3.12 or newer. From the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set `DEEPSEEK_API_KEY` in the local `.env` file. It is ignored by Git. The dashboard refuses to start without the key. Then run:

```powershell
.\.venv\Scripts\triage.exe dashboard
```

Open <http://127.0.0.1:8765/>. Choose a sample or upload a `.log` or `.txt` file, check the permission box, and click **Analyze with DeepSeek**. This sends the submitted log to DeepSeek and may incur API charges. Remove sensitive information before submission. Redaction of common secret assignments is best effort. The key stays on the server and is never sent to the browser.

The dashboard accepts at most 20,000 characters per log. It keeps no raw log history. Reports remain in the browser until downloaded. Each report needs human review; remediation commands are never executed.

## CLI

The CLI also uses DeepSeek only and requires an explicit transmission flag:

```powershell
.\.venv\Scripts\triage.exe analyze-file --file samples\disk_full.log --allow-external-ai --output reports\analysis.json
.\.venv\Scripts\triage.exe analyze-file --file samples\disk_full.log --allow-external-ai --format markdown --output reports\analysis.md
.\.venv\Scripts\triage.exe validate --file reports\analysis.json
```

`analyze-file` accepts JUnit XML and extracts failed cases before sending them to DeepSeek. It does not support offline classification. `--model` overrides the default `deepseek-flash` model.

## Tests and quality

The automated suite mocks DeepSeek transport and makes no live API calls:

```powershell
.\.venv\Scripts\python.exe -m pytest --basetemp .tmpbuild\pytest -p no:cacheprovider --cov=triage --cov-report=term-missing --cov-report=xml:coverage.xml --junitxml=junit.xml
.\.venv\Scripts\python.exe -m ruff check src tests
.\.venv\Scripts\triage.exe quality-check --path tests --strict
.\.venv\Scripts\triage.exe coverage-check --file coverage.xml --threshold 80
```

The dashboard reads `coverage.xml` and `junit.xml` if available. Run tests before starting it to display current results.

## Public deployment

The Dockerfile runs Waitress with an unprivileged user. A public deployment needs a persistent volume for `/data/quota.sqlite`, TLS termination at a reverse proxy, a server-side `DEEPSEEK_API_KEY` secret, and `TRIAGE_ALLOWED_HOSTS` set to the public hostname. See [deployment instructions](docs/DEPLOYMENT.md). No hosting service is configured or published by this repository.

Anonymous analysis has an atomic, persistent cap of **3 submissions globally per UTC day**, plus **2 per client IP per UTC day**. A model request consumes one submission even if DeepSeek fails, bounding API usage. These caps can be configured by environment variables, but raising them increases cost exposure. Client IP is taken from the direct server connection; a reverse proxy therefore shares one IP budget unless a trusted proxy is explicitly configured. Never trust arbitrary forwarded headers.

See [security notes](docs/SECURITY.md) and [AI validation](docs/AI_VALIDATION.md).
