# Recruiter demo

The public demo is a static site built from the repository's synthetic sample logs. Visitors can choose a scenario, inspect the deterministic finding and evidence, and download JSON or Markdown. It has no upload endpoint, log submission, Claude integration, credentials, or runtime Python service.

The build uses the Python virtual environment already present at `.venv`. No deployment environment variables are required. `.env.example` documents this, while the local `.env` is ignored by Git and is not read by the static site. Do not upload either file with `demo-site/`.

## Build on Windows PowerShell

From the repository root, with the project installed in `.venv`:

```powershell
New-Item -ItemType Directory -Force .tmpbuild | Out-Null
.\.venv\Scripts\python.exe -m pytest --basetemp .tmpbuild\pytest -p no:cacheprovider --cov=triage --cov-report=xml:coverage.xml --junitxml=junit.xml
.\.venv\Scripts\python.exe scripts\build_demo.py
```

The build writes `demo-site/index.html`, `app.css`, `app.js`, and `demo-data.json`. The quality cards reflect the test artifacts present when the site was built. Rebuild after running tests to refresh them. The generated directory is ignored by Git.

## Preview locally

```powershell
.\.venv\Scripts\python.exe -m http.server 8000 --bind 127.0.0.1 --directory demo-site
```

Open <http://127.0.0.1:8000/>. Select a scenario and try both downloads. Press `Ctrl+C` to stop the preview.

## Publish later

Upload the **contents** of `demo-site/` to the root of any static hosting service. Set its publish directory to `demo-site` if it builds from this repository. No environment variables or API keys are required. Keep the local dashboard private for analyzing real logs. Do not publish generated reports from private logs.
