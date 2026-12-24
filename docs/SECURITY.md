# Security
No credentials are stored. Offline CLI analysis and the dashboard do not make external requests. The dashboard binds to `127.0.0.1`, restricts host and origin headers, limits request size, and renders log data as text. Logs are processed in memory, but browser downloads and CLI reports can contain sensitive excerpts. Protect those files and do not execute suggested remediation without review.

The CLI calls Claude or DeepSeek only when both `--mode ai` and `--allow-external-ai` are supplied. Its redaction is best effort; inspect logs before opting in. Model output is validated against the report evidence. Neither API key is stored in the repository or loaded from `.env` automatically.
