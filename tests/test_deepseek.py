import json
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


def test_cli_deepseek_requires_opt_in_and_key(monkeypatch, tmp_path):
    runner = CliRunner()
    args = ["analyze-file", "--file", "samples/disk_full.log", "--mode", "ai", "--provider", "deepseek"]
    blocked = runner.invoke(app, args)
    assert blocked.exit_code != 0
    assert "--allow-external-ai" in blocked.output

    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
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
        "triage.cli.DeepSeekProvider.complete",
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

    monkeypatch.setattr("triage.cli.DeepSeekProvider.complete", fail)
    result = CliRunner().invoke(app, [
        "analyze-file", "--file", "samples/disk_full.log", "--provider", "deepseek",
        "--output", str(tmp_path / "offline.json"),
    ])
    assert result.exit_code == 0, result.output
    report = json.loads((tmp_path / "offline.json").read_text(encoding="utf-8"))
    assert report["ai_provider"] == "none"
