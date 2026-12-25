"""WSGI product UI: DeepSeek-only analysis with bounded anonymous traffic."""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from .ai import DEFAULT_MODEL, MAX_LOG_CHARS, DeepSeekError, analyze_log, load_api_key
from .core import markdown
from .quality import quality_snapshot
from .quota import DailyQuota

STATIC = Path(__file__).with_name("static")
LOGGER = logging.getLogger(__name__)
MAX_BODY_BYTES = 32_768
SAMPLE_NAMES = (
    "python_module_missing.log", "permission_denied.log", "disk_full.log",
    "oom.log", "dns_failure.log", "database_failure.log",
    "service_start_failure.log", "build_timeout.log", "container_failure.log",
    "dependency_conflict.log", "missing_config.log", "pytest/test_failure.log",
    "deepseek_smoke.log",
)


class DashboardApp:
    def __init__(
        self,
        root: Path | None = None,
        allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost"),
        daily_limit: int = 3,
        per_ip_limit: int = 2,
        quota_path: Path | None = None,
        model: str = DEFAULT_MODEL,
    ):
        root = root or Path.cwd()
        self.root = root
        self.allowed_hosts = frozenset(host.lower() for host in allowed_hosts)
        if not self.allowed_hosts:
            raise ValueError("at least one allowed host is required")
        self.model = model
        self.quota = DailyQuota(quota_path or root / ".triage" / "quota.sqlite",
                                daily_limit, per_ip_limit)
        self.quality = quality_snapshot(root)
        self.quality["issues"] = [
            issue.replace(str(root) + os.sep, "") for issue in self.quality["issues"]
        ]

    def __call__(self, environ, start_response):
        host = environ.get("HTTP_HOST", "")
        host_name = host.split(":", 1)[0].lower().rstrip(".")
        if host_name not in self.allowed_hosts:
            return self._json(start_response, "403 Forbidden", {"error": "Host is not allowed"})
        method = environ.get("REQUEST_METHOD", "GET")
        path = environ.get("PATH_INFO", "/")
        if method == "GET":
            static_files = {
                "/": ("index.html", "text/html; charset=utf-8"),
                "/app.css": ("app.css", "text/css; charset=utf-8"),
                "/app.js": ("app.js", "text/javascript; charset=utf-8"),
            }
            if path in static_files:
                name, content_type = static_files[path]
                return self._respond(
                    start_response, "200 OK", (STATIC / name).read_bytes(), content_type
                )
            if path == "/health":
                return self._json(start_response, "200 OK", {"status": "ok"})
            if path == "/api/samples":
                samples = [
                    {"name": name, "text": (self.root / "samples" / name).read_text(encoding="utf-8")}
                    for name in SAMPLE_NAMES if (self.root / "samples" / name).is_file()
                ]
                return self._json(start_response, "200 OK", samples)
            if path == "/api/quality":
                return self._json(start_response, "200 OK", self.quality)
            return self._json(start_response, "404 Not Found", {"error": "Not found"})
        if method != "POST" or path != "/api/analyze":
            return self._json(start_response, "404 Not Found", {"error": "Not found"})
        origin = environ.get("HTTP_ORIGIN")
        if origin:
            parsed = urlsplit(origin)
            if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() != host.lower():
                return self._json(start_response, "403 Forbidden", {"error": "Invalid origin"})
        if environ.get("HTTP_SEC_FETCH_SITE") == "cross-site":
            return self._json(start_response, "403 Forbidden", {"error": "Cross-site request"})
        if environ.get("CONTENT_TYPE", "").split(";", 1)[0].lower() != "application/json":
            return self._json(start_response, "415 Unsupported Media Type",
                              {"error": "Expected application/json"})
        try:
            length = int(environ.get("CONTENT_LENGTH", ""))
        except ValueError:
            return self._json(start_response, "411 Length Required", {"error": "Length required"})
        if not 1 <= length <= MAX_BODY_BYTES:
            return self._json(start_response, "413 Content Too Large",
                              {"error": "Request exceeds the 32 KB limit"})
        try:
            payload = json.loads(environ["wsgi.input"].read(length))
            if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
                raise ValueError("Expected a text log")
            if payload.get("consent") is not True:
                raise ValueError("Confirm that this log may be sent to DeepSeek")
            log = payload["text"]
            if not log.strip():
                raise ValueError("Log is empty")
            if len(log) > MAX_LOG_CHARS:
                raise ValueError(f"Log exceeds {MAX_LOG_CHARS:,} characters")
            raw_source = payload.get("source", "pasted log")
            if not isinstance(raw_source, str):
                raise ValueError("Invalid source name")
            source = re.split(r"[\\/]", raw_source)[-1]
            source = re.sub(r"[\x00-\x1f\x7f]", "", source)[:100] or "pasted log"
        except (ValueError, UnicodeError, KeyError):
            return self._json(start_response, "400 Bad Request", {"error": "Invalid log or consent"})
        key = load_api_key(self.root / ".env")
        if not key:
            return self._json(start_response, "503 Service Unavailable",
                              {"error": "DeepSeek is not configured"})
        try:
            accepted, reason, retry_after = self.quota.consume(
                environ.get("REMOTE_ADDR", "unknown")
            )
        except (sqlite3.Error, OSError):
            return self._json(start_response, "503 Service Unavailable",
                              {"error": "Request quota is unavailable"})
        if not accepted:
            return self._json(start_response, "429 Too Many Requests", {"error": reason},
                              [("Retry-After", str(retry_after))])
        try:
            report = analyze_log(log, source, key, self.model)
        except DeepSeekError as exc:
            LOGGER.warning("DeepSeek analysis failed: code=%s http_status=%s",
                           exc.code, exc.http_status)
            return self._json(start_response, "502 Bad Gateway",
                              {"error": str(exc), "code": exc.code})
        except (RuntimeError, ValueError):
            LOGGER.warning("DeepSeek analysis failed: unexpected provider or validation error")
            return self._json(start_response, "502 Bad Gateway",
                              {"error": "DeepSeek analysis failed; try again later",
                               "code": "analysis"})
        return self._json(start_response, "200 OK", {
            "report": report.model_dump(mode="json"),
            "markdown": markdown(report),
        })

    @staticmethod
    def _respond(start_response, status: str, body: bytes, content_type: str,
                 extra_headers: list[tuple[str, str]] | None = None):
        headers = [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
            ("X-Frame-Options", "DENY"),
            ("Referrer-Policy", "no-referrer"),
            ("Content-Security-Policy", (
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'"
            )),
        ]
        headers.extend(extra_headers or [])
        start_response(status, headers)
        return [body]

    @classmethod
    def _json(cls, start_response, status: str, payload: dict | list,
              extra_headers: list[tuple[str, str]] | None = None):
        return cls._respond(start_response, status, json.dumps(payload).encode("utf-8"),
                            "application/json; charset=utf-8", extra_headers)


def create_app(root: Path | None = None) -> DashboardApp:
    root = root or Path.cwd()
    hosts = tuple(
        part.strip() for part in os.environ.get("TRIAGE_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
        if part.strip()
    )
    return DashboardApp(
        root=root,
        allowed_hosts=hosts,
        daily_limit=int(os.environ.get("TRIAGE_DAILY_LIMIT", "3")),
        per_ip_limit=int(os.environ.get("TRIAGE_PER_IP_LIMIT", "2")),
        quota_path=Path(os.environ.get("TRIAGE_QUOTA_DB", str(root / ".triage" / "quota.sqlite"))),
        model=os.environ.get("TRIAGE_DEEPSEEK_MODEL", DEFAULT_MODEL),
    )


def serve(host: str = "127.0.0.1", port: int = 8765, root: Path | None = None) -> None:
    from waitress import serve as waitress_serve

    if not 1 <= port <= 65535:
        raise ValueError("port must be between 1 and 65535")
    root = root or Path.cwd()
    app = create_app(root)
    if host not in {"127.0.0.1", "localhost"} and app.allowed_hosts <= {"127.0.0.1", "localhost"}:
        raise ValueError("Set TRIAGE_ALLOWED_HOSTS before binding a public interface")
    if not load_api_key(root / ".env"):
        raise ValueError("DEEPSEEK_API_KEY is not configured")
    print(f"DeepSeek dashboard: http://{host}:{port}/", flush=True)
    waitress_serve(app, host=host, port=port, threads=4,
                   max_request_body_size=MAX_BODY_BYTES, channel_timeout=120)
