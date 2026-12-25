import io
import json

import pytest

from triage.dashboard import DashboardApp
from triage.quality import quality_snapshot


def request(app, path="/", method="GET", payload=None, host="localhost", origin=None,
            remote="1.1.1.1", content_type="application/json"):
    body = json.dumps(payload).encode() if payload is not None else b""
    env = {
        "REQUEST_METHOD": method, "PATH_INFO": path, "HTTP_HOST": host,
        "REMOTE_ADDR": remote, "CONTENT_TYPE": content_type,
        "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body),
    }
    if origin is not None:
        env["HTTP_ORIGIN"] = origin
    result = {}

    def start_response(status, headers):
        result["status"] = int(status.split()[0])
        result["headers"] = dict(headers)

    data = b"".join(app(env, start_response))
    result["body"] = json.loads(data) if result["headers"]["Content-Type"].startswith(
        "application/json") else data
    return result


@pytest.fixture
def app(tmp_path, monkeypatch):
    (tmp_path / "samples").mkdir()
    (tmp_path / "samples" / "disk_full.log").write_text("Disk full", encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-key")
    return DashboardApp(root=tmp_path, quota_path=tmp_path / "quota.sqlite")


def test_ui_samples_quality_and_security_headers(app):
    page = request(app)
    assert page["status"] == 200
    assert b"Analyze with DeepSeek" in page["body"]
    assert b"DETERMINISTIC ENGINE" not in page["body"]
    assert page["headers"]["Content-Security-Policy"]
    assert page["headers"]["Cache-Control"] == "no-store"
    assert request(app, "/api/samples")["body"] == [
        {"name": "disk_full.log", "text": "Disk full"}]
    assert request(app, "/api/quality")["body"]["coverage_percent"] is None
    assert request(app, "/health")["body"] == {"status": "ok"}
    assert request(app, "/missing")["status"] == 404


@pytest.mark.parametrize("payload,host,origin,content_type,expected", [
    ({"text": "error", "consent": False}, "localhost", None, "application/json", 400),
    ({"text": " ", "consent": True}, "localhost", None, "application/json", 400),
    ({"text": "error", "consent": True}, "evil.example", None, "application/json", 403),
    ({"text": "error", "consent": True}, "localhost", "https://evil.example", "application/json", 403),
    ({"text": "error", "consent": True}, "localhost", None, "text/plain", 415),
    ({"text": "x" * 20_001, "consent": True}, "localhost", None, "application/json", 400),
])
def test_rejected_requests_never_use_model(app, monkeypatch, payload, host, origin,
                                           content_type, expected):
    def fail(*args):
        raise AssertionError("model must not be called")

    monkeypatch.setattr("triage.dashboard.analyze_log", fail)
    result = request(app, "/api/analyze", "POST", payload, host, origin,
                     content_type=content_type)
    assert result["status"] == expected


def test_web_analysis_uses_model_and_enforces_quota(app, monkeypatch):
    from triage.ai import analyze_log

    calls = []

    class FakeProvider:
        def __init__(self, key, model):
            assert key == "fake-key"

        def complete(self, prompt):
            calls.append(prompt)
            return json.dumps({
                "category": "disk_space", "severity": "high", "confidence": 0.9,
                "summary": "Disk full", "evidence_lines": [1],
                "remediation": ["Free space"],
            })

    monkeypatch.setattr("triage.dashboard.analyze_log", lambda log, source, key, model:
                        analyze_log(log, source, key, model, FakeProvider))
    payload = {"text": "Disk full token=hidden", "source": "../sample.log", "consent": True}
    first = request(app, "/api/analyze", "POST", payload)
    assert first["status"] == 200
    assert first["body"]["report"]["source"] == "sample.log"
    assert first["body"]["report"]["finding"]["evidence"][0]["line"] == 1
    assert "## Remediation" in first["body"]["markdown"]
    assert "hidden" not in calls[0]
    assert request(app, "/api/analyze", "POST", payload)["status"] == 200
    denied = request(app, "/api/analyze", "POST", payload)
    assert denied["status"] == 429
    assert int(denied["headers"]["Retry-After"]) > 0
    assert request(app, "/api/analyze", "POST", payload, remote="2.2.2.2")["status"] == 200
    assert request(app, "/api/analyze", "POST", payload, remote="3.3.3.3")["status"] == 429
    assert len(calls) == 3


def test_missing_key_fails_closed(app, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    result = request(app, "/api/analyze", "POST", {"text": "error", "consent": True})
    assert result["status"] == 503
    assert "configured" in result["body"]["error"]


def test_provider_error_is_specific_and_does_not_expose_secrets(app, monkeypatch):
    from triage.ai import DeepSeekError

    def fail(*args):
        raise DeepSeekError("balance", "DeepSeek account balance is insufficient; "
                            "contact the site owner.", 402)

    monkeypatch.setattr("triage.dashboard.analyze_log", fail)
    result = request(app, "/api/analyze", "POST", {
        "text": "password=private-secret", "consent": True,
    })
    assert result["status"] == 502
    assert result["body"]["code"] == "balance"
    assert "balance" in result["body"]["error"]
    assert "private-secret" not in json.dumps(result["body"])


def test_quality_snapshot_reads_artifacts(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    (tmp_path / "coverage.xml").write_text('<coverage line-rate="0.875"/>')
    (tmp_path / "junit.xml").write_text(
        '<testsuite tests="3" failures="1" errors="0" skipped="1"/>')
    quality = quality_snapshot(tmp_path)
    assert quality["coverage_percent"] == 87.5
    assert quality["test_results"]["tests"] == 3
