# AI validation

Live transport uses Anthropic Messages API or DeepSeek Chat Completions API only after explicit `--mode ai --allow-external-ai`. Use `--provider claude` with `ANTHROPIC_API_KEY` or `--provider deepseek` with `DEEPSEEK_API_KEY`. Before the call, log text is bounded and secret-like key/token/password/secret assignments are redacted. The system prompt treats the logs as untrusted data. JSON is validated against Pydantic and cited evidence line numbers must exist in deterministic evidence. AI recommendations remain human-reviewed; no command is executed.

Offline and mock tests replace HTTP with a local mock. No real API request is part of the test suite.
