# AI validation

CLI live transport uses Anthropic Messages API or DeepSeek Chat Completions API only after explicit `--mode ai --allow-external-ai`. The local dashboard calls DeepSeek only through its separate send button. Use `--provider claude` with `ANTHROPIC_API_KEY` or `--provider deepseek` with `DEEPSEEK_API_KEY`. Keys can be read from the process environment or a local ignored `.env`; process values take precedence. Before the call, log text is bounded and secret-like key/token/password/secret assignments are redacted. The system prompt treats the logs as untrusted data. JSON is validated against Pydantic. Cited evidence line numbers must exist in the supplied source lines or deterministic finding. Valid cited lines not already in the finding are attached to the report. AI recommendations remain human-reviewed; no command is executed.

Offline and mock tests replace HTTP with a local mock. No real API request is part of the test suite.
