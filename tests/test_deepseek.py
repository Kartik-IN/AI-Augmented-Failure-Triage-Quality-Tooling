import json
import urllib.error

import pytest

from triage.ai import DeepSeekError, DeepSeekProvider, analyze_log, load_api_key
from triage.core import Investigation, markdown


def model_result(**changes):
    result = {
        "category": "disk_space", "severity": "critical", "confidence": 0.94,
        "summary": "Disk is full", "evidence_lines": [2],
        "remediation": ["Inspect filesystem usage"],
    }
    result.update(changes)
    return json.dumps(result)


def test_model_owns_finding_and_evidence_is_verified():
    class FakeProvider:
        def __init__(self, key, model):
            assert key == "fake-key"
            assert model == "deepseek-flash"

        def complete(self, prompt):
            assert "hidden-value" not in prompt
            assert "[2] No space left on device" in prompt
            return model_result(evidence_lines=["Line 2: No space left on device", 2])

    report = analyze_log("password=hidden-value\nNo space left on device", "sample.log",
                         "fake-key", provider_class=FakeProvider)
    assert report.provider == "deepseek"
    assert report.finding.category == "disk_space"
    assert [item.line for item in report.finding.evidence] == [2]
    assert "Inspect filesystem usage" in markdown(report)
    assert Investigation.model_validate_json(report.model_dump_json()).finding == report.finding


@pytest.mark.parametrize("raw", [
    model_result(evidence_lines=[99]),
    model_result(evidence_lines=[]),
    model_result(confidence=1.4),
    model_result(severity="urgent"),
    "not json",
])
def test_invalid_model_results_fail_without_leaking_output(raw):
    class FakeProvider:
        def __init__(self, key, model):
            pass

        def complete(self, prompt):
            return raw

    with pytest.raises(DeepSeekError) as error:
        analyze_log("No space left on device", "sample", "fake", provider_class=FakeProvider)
    assert "No space left" not in str(error.value)


def test_transport_uses_deepseek_json_mode_without_real_network(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self, *_):
            return json.dumps({"choices": [{"finish_reason": "stop", "message": {
                "content": model_result()}}]}).encode()

    def fake_urlopen(request, timeout):
        assert request.full_url == "https://api.deepseek.com/chat/completions"
        assert request.get_header("Authorization") == "Bearer fake-key"
        assert json.loads(request.data)["response_format"] == {"type": "json_object"}
        assert timeout == 60
        return Response()

    monkeypatch.setattr("triage.ai.urllib.request.urlopen", fake_urlopen)
    assert DeepSeekProvider("fake-key").complete("log") == model_result()


@pytest.mark.parametrize("status,code,words", [
    (400, "invalid_request", "configured model"),
    (401, "authentication", "API key"),
    (402, "balance", "balance"),
    (429, "rate_limit", "rate limiting"),
    (503, "service", "unavailable"),
])
def test_transport_handles_http_errors_without_key_or_body(monkeypatch, status, code, words):
    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, status, "secret body", {}, None)

    monkeypatch.setattr("triage.ai.urllib.request.urlopen", fake_urlopen)
    with pytest.raises(DeepSeekError, match=words) as error:
        DeepSeekProvider("private-key").complete("log")
    assert error.value.code == code
    assert error.value.http_status == status
    assert "private-key" not in str(error.value)
    assert "secret body" not in str(error.value)


def test_key_precedence_and_missing_file(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("DEEPSEEK_API_KEY='file-key'\n", encoding="utf-8")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    assert load_api_key(env) == "file-key"
    monkeypatch.setenv("DEEPSEEK_API_KEY", "process-key")
    assert load_api_key(env) == "process-key"
