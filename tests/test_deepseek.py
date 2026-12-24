import json
import urllib.error
from pathlib import Path

import pytest
from typer.testing import CliRunner

from triage.ai import DeepSeekProvider
from triage.cli import app


def test_deepseek_transport_uses_documented_chat_api(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return json.dumps({
                "choices": [{
                    "finish_reason": "stop",
                    "message": {"content": '{"summary":"ok"}'},
                }],
            }).encode()

    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["method"] = request.get_method()
        seen["authorization"] = request.get_header("Authorization")
        seen["body"] = json.loads(request.data)
        seen["timeout"] = timeout
        return Response()

    monkeypatch.setattr("triage.ai.urllib.request.urlopen", fake_urlopen)
    assert DeepSeekProvider("fake-key", "deepseek-flash").complete("safe prompt") == '{"summary":"ok"}'
    assert seen["url"] == "https://api.deepseek.com/chat/completions"
    assert seen["method"] == "POST"
    assert seen["authorization"] == "Bearer fake-key"
    assert seen["body"]["model"] == "deepseek-flash"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["messages"][1]["content"] == "safe prompt"
    assert seen["timeout"] == 60


@pytest.mark.parametrize("finish,content", [("length", "{}"), ("stop", "  ")])
def test_deepseek_rejects_incomplete_output(monkeypatch, finish, content):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return json.dumps({
                "choices": [{"finish_reason": finish, "message": {"content": content}}],
            }).encode()

    monkeypatch.setattr("triage.ai.urllib.request.urlopen", lambda request, timeout: Response())
    with pytest.raises(ValueError, match="DeepSeek response"):
        DeepSeekProvider("fake-key").complete("safe prompt")


def test_deepseek_distinguishes_connection_and_timeout(monkeypatch):
    def fail_connection(request, timeout):
        raise urllib.error.URLError("network blocked")

    monkeypatch.setattr("triage.ai.urllib.request.urlopen", fail_connection)
    with pytest.raises(RuntimeError, match="outbound network access"):
        DeepSeekProvider("fake-key").complete("safe prompt")

    def fail_timeout(request, timeout):
        raise urllib.error.URLError(TimeoutError("timed out"))

    monkeypatch.setattr("triage.ai.urllib.request.urlopen", fail_timeout)
    with pytest.raises(RuntimeError, match="timed out"):
        DeepSeekProvider("fake-key").complete("safe prompt")


def test_cli_deepseek_requires_opt_in_and_key(monkeypatch, tmp_path):
    runner = CliRunner()
    args = ["analyze-file", "--file", "samples/disk_full.log", "--mode", "ai", "--provider", "deepseek"]
    blocked = runner.invoke(app, args)
    assert blocked.exit_code != 0
    assert "--allow-external-ai" in blocked.output

    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with monkeypatch.context() as patch:
        patch.setattr("triage.ai.load_api_key", lambda name, env_file=None: None)
        missing_key = runner.invoke(app, args + ["--allow-external-ai"])
    assert missing_key.exit_code != 0
    assert "DEEPSEEK_API_KEY is not configured" in missing_key.output

    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-key")
    seen = {}

    def fake_complete(self, prompt):
        seen["model"] = self.model
        return json.dumps({
            "summary": "Check the disk", "hypotheses": [], "evidence_lines": [],
            "steps": ["Inspect usage"], "confidence": 0.8,
        })

    monkeypatch.setattr(
        "triage.ai.DeepSeekProvider.complete",
        fake_complete,
    )
    output = tmp_path / "deepseek.json"
    result = runner.invoke(app, args + ["--allow-external-ai", "--output", str(output)])
    assert result.exit_code == 0, result.output
    report = json.loads(Path(output).read_text(encoding="utf-8"))
    assert report["ai_provider"] == "deepseek"
    assert report["ai_validation"] == "validated_evidence"
    assert "Inspect usage" in report["finding"]["remediation"]
    assert seen["model"] == "deepseek-flash"


def test_offline_mode_never_calls_deepseek(monkeypatch, tmp_path):
    def fail(self, prompt):
        raise AssertionError("offline mode called DeepSeek")

    monkeypatch.setattr("triage.ai.DeepSeekProvider.complete", fail)
    result = CliRunner().invoke(app, [
        "analyze-file", "--file", "samples/disk_full.log", "--provider", "deepseek",
        "--output", str(tmp_path / "offline.json"),
    ])
    assert result.exit_code == 0, result.output
    report = json.loads((tmp_path / "offline.json").read_text(encoding="utf-8"))
    assert report["ai_provider"] == "none"


def test_local_env_key_is_used_without_exposing_it(monkeypatch, tmp_path):
    from triage.ai import load_api_key

    env_file = tmp_path / ".env"
    env_file.write_text(
        "# local only\nDEEPSEEK_API_KEY=\nDEEPSEEK_API_KEY='fake-file-key'\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    assert load_api_key("DEEPSEEK_API_KEY", env_file) == "fake-file-key"
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-process-key")
    assert load_api_key("DEEPSEEK_API_KEY", env_file) == "fake-process-key"


def test_ai_citation_text_is_normalized_then_verified():
    from triage.ai import validate_ai
    from triage.core import analyze

    report = analyze("No space left on device")
    raw = json.dumps({
        "summary": "Disk is full", "hypotheses": [],
        "evidence_lines": ["Line 1: No space left on device"],
        "steps": [], "confidence": 0.8,
    })
    assert validate_ai(raw, report).evidence_lines == [1]
    invalid = raw.replace("Line 1:", "Line 99:")
    with pytest.raises(ValueError, match="absent from report"):
        validate_ai(invalid, report)
    with pytest.raises(ValueError, match="absent from source log"):
        validate_ai(invalid, report, "No space left on device")


def test_ai_can_cite_other_real_log_lines_and_adds_evidence(monkeypatch, tmp_path):
    from triage.ai import review_with_ai
    from triage.core import analyze

    log = "step 1: packaging\nNo space left on device\nartifact upload skipped"
    report = analyze(log)
    (tmp_path / ".env").write_text("DEEPSEEK_API_KEY=fake-key\n", encoding="utf-8")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(
        "triage.ai.DeepSeekProvider.complete",
        lambda self, prompt: json.dumps({
            "summary": "Disk exhausted", "hypotheses": [], "evidence_lines": [2, 3],
            "steps": ["Check capacity"], "confidence": 0.9,
        }),
    )
    reviewed = review_with_ai(log, report, "deepseek", env_file=tmp_path / ".env")
    assert [item.line for item in reviewed.finding.evidence] == [2, 3]
    assert reviewed.finding.evidence[1].text == "artifact upload skipped"


def test_ai_schema_error_does_not_echo_model_content():
    from triage.ai import validate_ai
    from triage.core import analyze

    raw = json.dumps({
        "summary": "secret-from-log", "hypotheses": [],
        "evidence_lines": ["not a line"], "steps": [], "confidence": 0.8,
    })
    with pytest.raises(ValueError, match="expected schema") as exc:
        validate_ai(raw, analyze("No space left on device"))
    assert "secret-from-log" not in str(exc.value)
