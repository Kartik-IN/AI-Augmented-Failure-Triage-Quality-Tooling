# Public deployment preparation

This repository contains deployment files only. It has not been published.

1. Provision a host with Docker and an HTTPS reverse proxy. Route a public hostname to the container's port 8765. Keep the container port private to the proxy.
2. Store `DEEPSEEK_API_KEY` as a server-side secret. Set `TRIAGE_ALLOWED_HOSTS` to the public hostname (no scheme). Do not put the key in a build argument, source file, client bundle, or repository.
3. Mount persistent writable storage at `/data` for `TRIAGE_QUOTA_DB=/data/quota.sqlite`. Losing this database resets the daily budget.
4. Build and run on the host, substituting your real hostname and secret manager values:

```powershell
docker build -t failure-triage .
docker run --rm -p 127.0.0.1:8765:8765 --mount type=volume,src=triage-quota,dst=/data -e TRIAGE_ALLOWED_HOSTS=triage.example.com -e DEEPSEEK_API_KEY failure-triage
```

The example binds to host loopback for a local reverse proxy. Configure TLS, request body limits, and security headers at the proxy. Keep only one application host using the SQLite quota database. For multiple hosts, replace the quota with a shared transactional service first. Behind a reverse proxy, all visitors share the proxy's per-IP allowance unless trusted proxy configuration is explicitly set; this fails closed for cost protection. Do not enable forwarded-header trust for untrusted clients.

The global daily cap defaults to 3 analyses and the per-IP cap to 2. Set `TRIAGE_DAILY_LIMIT` and `TRIAGE_PER_IP_LIMIT` only after deciding an acceptable daily API budget. `TRIAGE_DEEPSEEK_MODEL` can override `deepseek-flash` if your account supports another model. Health check: `GET /health` with the configured Host header. Run pytest and Ruff before release. No real DeepSeek call is needed for automated tests.
