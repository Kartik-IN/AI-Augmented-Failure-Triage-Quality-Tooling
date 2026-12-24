# Architecture

The local dashboard is a small WSGI application served by Waitress. Its POST endpoint validates JSON input, consent, size, host, and origin before reserving an atomic SQLite quota entry. The log is line-numbered and redacted in memory, then sent to DeepSeek. Pydantic validates the response and source line citations. JSON and Markdown reports are returned to the browser, where downloads are generated. The server does not persist logs or reports.

The CLI uses the same DeepSeek analysis function with an explicit `--allow-external-ai` flag. JUnit failure extraction and Cobertura parsing remain separate quality utilities. The dashboard reads local test and coverage artifacts when available. Sample logs are synthetic input only; selecting a sample does not call DeepSeek until the visitor consents and clicks Analyze.
