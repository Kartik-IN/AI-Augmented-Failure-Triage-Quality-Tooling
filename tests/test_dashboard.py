import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from triage.dashboard import make_handler
from triage.quality import quality_snapshot


@pytest.fixture
def dashboard_server(tmp_path):
    samples = tmp_path / "samples"
    samples.mkdir()
    (samples / "disk_full.log").write_text("No space left on device", encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(tmp_path))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


def test_dashboard_serves_ui_samples_and_offline_analysis(dashboard_server):
    with urllib.request.urlopen(dashboard_server) as response:
        assert b"Analyze a failure" in response.read()
        assert response.headers["Content-Security-Policy"]
    with urllib.request.urlopen(dashboard_server + "/api/samples") as response:
        samples = json.load(response)
    assert samples == [{"name": "disk_full.log", "text": "No space left on device"}]
    payload = json.dumps({"text": samples[0]["text"], "source": "disk_full.log"}).encode()
    request = urllib.request.Request(
        dashboard_server + "/api/analyze", data=payload,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(request) as response:
        result = json.load(response)
    assert result["report"]["finding"]["category"] == "disk_space"
    assert result["report"]["mode"] == "offline"
    assert "## Remediation" in result["markdown"]


def test_dashboard_rejects_cross_origin_and_bad_input(dashboard_server):
    for payload, headers, expected in (
        (b'{}', {"Content-Type": "application/json"}, 400),
        (b'{"text":" "}', {"Content-Type": "application/json"}, 400),
        (b'{"text":"error"}', {"Content-Type": "text/plain"}, 415),
        (b'{"text":"error"}', {"Content-Type": "application/json", "Origin": "https://evil.example"}, 403),
    ):
        request = urllib.request.Request(
            dashboard_server + "/api/analyze", data=payload, headers=headers, method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(request)
        assert exc.value.code == expected


def test_dashboard_normalizes_uploaded_junit(dashboard_server):
    payload = json.dumps({
        "source": "results.xml",
        "text": '<testsuite><testcase classname="pkg" name="fails"><failure message="AssertionError: bad"/></testcase></testsuite>',
    }).encode()
    request = urllib.request.Request(
        dashboard_server + "/api/analyze", data=payload,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(request) as response:
        report = json.load(response)["report"]
    assert report["finding"]["category"] == "test_failure"
    assert report["finding"]["evidence"][0]["line"] == 1


def test_dashboard_deepseek_requires_key_and_explicit_endpoint(dashboard_server, tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    payload = json.dumps({
        "text": "No space left on device password=hidden-value", "source": "sample.log",
    }).encode()

    def request(path):
        return urllib.request.Request(
            dashboard_server + path, data=payload,
            headers={"Content-Type": "application/json"}, method="POST",
        )

    with urllib.request.urlopen(request("/api/analyze")) as response:
        offline = json.load(response)["report"]
    assert offline["mode"] == "offline"

    with pytest.raises(urllib.error.HTTPError) as missing:
        urllib.request.urlopen(request("/api/deepseek-review"))
    assert missing.value.code == 400
    assert "DEEPSEEK_API_KEY is not configured" in missing.value.read().decode()

    (tmp_path / ".env").write_text("DEEPSEEK_API_KEY=fake-test-key\n", encoding="utf-8")
    seen = {}

    def fake_complete(self, prompt):
        seen["model"] = self.model
        seen["prompt"] = prompt
        return json.dumps({
            "summary": "Inspect disk usage", "hypotheses": [], "evidence_lines": [1],
            "steps": ["Check filesystem capacity"], "confidence": 0.8,
        })

    monkeypatch.setattr("triage.ai.DeepSeekProvider.complete", fake_complete)
    with urllib.request.urlopen(request("/api/deepseek-review")) as response:
        reviewed = json.load(response)["report"]
    assert reviewed["mode"] == "ai"
    assert reviewed["ai_provider"] == "deepseek"
    assert reviewed["ai_validation"] == "validated_evidence"
    assert seen["model"] == "deepseek-flash"
    assert "hidden-value" not in seen["prompt"]
    assert "fake-test-key" not in seen["prompt"]


def test_quality_snapshot_reads_artifacts_and_reports_missing(tmp_path):
    empty = quality_snapshot(tmp_path)
    assert empty["coverage_percent"] is None
    assert empty["test_results"] is None
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_example.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (tmp_path / "coverage.xml").write_text('<coverage line-rate="0.875"/>', encoding="utf-8")
    (tmp_path / "junit.xml").write_text(
        '<testsuites><testsuite tests="3" failures="1" errors="0" skipped="1"/></testsuites>',
        encoding="utf-8",
    )
    result = quality_snapshot(Path(tmp_path))
    assert result["coverage_percent"] == 87.5
    assert result["test_results"] == {"tests": 3, "failures": 1, "errors": 0, "skipped": 1}
    assert result["issues"] == []
