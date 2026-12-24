"""Local-only, standard-library dashboard for deterministic failure triage."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .ai import review_with_ai
from .core import analyze, markdown
from .formats import parse_junit_text
from .quality import quality_snapshot

MAX_LOG_BYTES = 1_000_000
STATIC = Path(__file__).with_name("static")
ROOT = Path.cwd()
SAMPLE_NAMES = (
    "python_module_missing.log", "permission_denied.log", "disk_full.log",
    "oom.log", "dns_failure.log", "database_failure.log",
    "service_start_failure.log", "build_timeout.log", "container_failure.log",
    "dependency_conflict.log", "missing_config.log", "pytest/test_failure.log",
    "deepseek_smoke.log",
)


def make_handler(root: Path = ROOT):
    class DashboardHandler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, data: dict | list) -> None:
            self._send(status, json.dumps(data).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self) -> None:
            if not self._local_host():
                self._json(403, {"error": "Local host required"})
                return
            path = urlsplit(self.path).path
            files = {
                "/": ("index.html", "text/html; charset=utf-8"),
                "/app.css": ("app.css", "text/css; charset=utf-8"),
                "/app.js": ("app.js", "text/javascript; charset=utf-8"),
            }
            if path in files:
                name, content_type = files[path]
                self._send(200, (STATIC / name).read_bytes(), content_type)
            elif path == "/api/samples":
                samples = []
                for name in SAMPLE_NAMES:
                    file = root / "samples" / name
                    if file.is_file():
                        samples.append({"name": name, "text": file.read_text(encoding="utf-8")})
                self._json(200, samples)
            elif path == "/api/quality":
                self._json(200, quality_snapshot(root))
            else:
                self._json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            if not self._local_host():
                self._json(403, {"error": "Local host required"})
                return
            path = urlsplit(self.path).path
            if path not in {"/api/analyze", "/api/deepseek-review"}:
                self._json(404, {"error": "Not found"})
                return
            origin = self.headers.get("Origin")
            host = self.headers.get("Host")
            if origin and origin not in {f"http://{host}", f"https://{host}"}:
                self._json(403, {"error": "Cross-origin requests are not allowed"})
                return
            if self.headers.get_content_type() != "application/json":
                self._json(415, {"error": "Expected application/json"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length < 1 or length > MAX_LOG_BYTES:
                self._json(413, {"error": "Log must be between 1 byte and 1 MB"})
                return
            try:
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
                    raise ValueError("Expected a text log")
                source = payload.get("source", "pasted log")
                if not isinstance(source, str) or len(source) > 200:
                    raise ValueError("Invalid source name")
                content = parse_junit_text(payload["text"]) if source.lower().endswith(".xml") else payload["text"]
                report = analyze(content, source)
                if path == "/api/deepseek-review":
                    review_with_ai(content, report, "deepseek", env_file=root / ".env")
            except RuntimeError as exc:
                self._json(502, {"error": str(exc)})
                return
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, ET.ParseError, OSError) as exc:
                self._json(400, {"error": str(exc)})
                return
            self._json(200, {"report": report.model_dump(mode="json"), "markdown": markdown(report)})

        def _local_host(self) -> bool:
            host = self.headers.get("Host", "").split(":", 1)[0].lower()
            return host in {"127.0.0.1", "localhost"}

        def log_message(self, format: str, *args: object) -> None:
            pass

    return DashboardHandler


def serve(port: int = 8765, root: Path = ROOT) -> None:
    if not 1 <= port <= 65535:
        raise ValueError("port must be between 1 and 65535")
    with ThreadingHTTPServer(("127.0.0.1", port), make_handler(root)) as server:
        print(f"Dashboard: http://127.0.0.1:{port}/", flush=True)
        server.serve_forever()
