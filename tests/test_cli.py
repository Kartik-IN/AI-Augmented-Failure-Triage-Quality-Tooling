import json

from typer.testing import CliRunner

from triage.cli import app
from triage.formats import parse_coverage, parse_junit

runner = CliRunner()


def test_cli_requires_opt_in_and_key(monkeypatch, tmp_path):
    log = tmp_path / "error.log"
    log.write_text("Disk full")
    args = ["analyze-file", "--file", str(log)]
    assert "--allow-external-ai" in runner.invoke(app, args).output
    monkeypatch.setattr("triage.cli.load_api_key", lambda: None)
    assert "DEEPSEEK_API_KEY" in runner.invoke(app, args + ["--allow-external-ai"]).output


def test_cli_reports_and_validation_use_deepseek(monkeypatch, tmp_path):
    log = tmp_path / "error.log"
    log.write_text("Disk full")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-key")
    monkeypatch.setattr("triage.ai.DeepSeekProvider.complete", lambda self, prompt: json.dumps({
        "category": "disk_space", "severity": "high", "confidence": 0.9,
        "summary": "Disk full", "evidence_lines": [1], "remediation": ["Free space"],
    }))
    output = tmp_path / "report.json"
    result = runner.invoke(app, ["analyze-file", "--file", str(log), "--allow-external-ai",
                                 "--output", str(output)])
    assert result.exit_code == 0, result.output
    assert json.loads(output.read_text())["provider"] == "deepseek"
    assert runner.invoke(app, ["validate", "--file", str(output)]).exit_code == 0
    md = tmp_path / "report.md"
    result = runner.invoke(app, ["analyze-file", "--file", str(log), "--allow-external-ai",
                                 "--format", "markdown", "--output", str(md)])
    assert result.exit_code == 0, result.output
    assert "Free space" in md.read_text()


def test_quality_and_coverage_commands(tmp_path):
    coverage = tmp_path / "coverage.xml"
    coverage.write_text('<coverage line-rate="0.81"/>')
    assert "81.00%" in parse_coverage(coverage)
    assert runner.invoke(app, ["coverage-check", "--file", str(coverage)]).exit_code == 0
    assert runner.invoke(app, ["coverage-check", "--file", str(coverage),
                               "--threshold", "90"]).exit_code == 1
    assert runner.invoke(app, ["quality-check", "--path", "tests", "--strict"]).exit_code == 0


def test_junit_failure_extraction(tmp_path):
    junit = tmp_path / "junit.xml"
    junit.write_text('<testsuite><testcase classname="pkg" name="broken">'
                     '<failure message="boom"/></testcase></testsuite>')
    assert parse_junit(junit) == "FAILED pkg.broken: boom"
