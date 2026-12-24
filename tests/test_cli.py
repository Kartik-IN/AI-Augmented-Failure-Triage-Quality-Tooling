from typer.testing import CliRunner

from triage.cli import app
from triage.formats import analyze_with_rules, load_rules, parse_coverage, parse_junit

runner=CliRunner()

def test_cli_sample_json_and_validate(tmp_path):
    report=tmp_path/"sample.json"
    result=runner.invoke(app,["analyze-file","--file","samples/pytest/test_failure.log","--output",str(report)])
    assert result.exit_code==0, result.output
    assert report.exists()
    checked=runner.invoke(app,["validate","--file",str(report)])
    assert checked.exit_code==0 and "valid:" in checked.output

def test_cli_markdown_and_junit(tmp_path):
    md=tmp_path/"report.md"
    result=runner.invoke(app,["analyze-file","--file","samples/linux/service_failure.log","--format","markdown","--output",str(md)])
    assert result.exit_code==0, result.output
    assert "service_failure" in md.read_text()
    xml=tmp_path/"junit.xml"
    xml.write_text('<testsuite><testcase classname="x" name="y"><failure message="bad"/></testcase></testsuite>')
    report=tmp_path/"j.json"
    result=runner.invoke(app,["analyze-file","--file",str(xml),"--output",str(report)])
    assert result.exit_code==0, result.output

def test_cli_rules_quality_and_coverage(tmp_path):
    rules=runner.invoke(app,["analyze-file","--file","samples/jenkins/missing_dependency.log","--rules","configs/example-rules.json","--output",str(tmp_path/"r.json")])
    assert rules.exit_code==0, rules.output
    quality=runner.invoke(app,["quality-check","--path","tests","--strict"])
    assert quality.exit_code==0, quality.output
    coverage=tmp_path/"cov.xml"
    coverage.write_text('<coverage line-rate="0.81"/>')
    result=runner.invoke(app,["coverage-check","--file",str(coverage),"--threshold","80"])
    assert result.exit_code==0, result.output
    result=runner.invoke(app,["coverage-check","--file",str(coverage),"--threshold","90"])
    assert result.exit_code==1

def test_cli_rejects_live_ai_without_provider():
    result=runner.invoke(app,["analyze-file","--file","samples/pytest/test_failure.log","--mode","ai"])
    assert result.exit_code != 0
    assert "--allow-external-ai" in result.output
def test_yaml_rules_and_namespace_xml(tmp_path):
    yaml=tmp_path/"rules.yaml"
    yaml.write_text('rules:\n  - pattern: "ZAP"\n    category: custom\n    severity: high\n    remediation: "inspect now"\n')
    assert load_rules(yaml)[0][1]=="custom"
    assert analyze_with_rules("ZAP","log",load_rules(yaml)).finding.category=="custom"
    junit=tmp_path/"j.xml"
    junit.write_text('<testsuites xmlns="urn:test"><testsuite><testcase classname="pkg.C" name="bad"><error message="boom"/></testcase></testsuite></testsuites>')
    assert "FAILED pkg.C.bad: boom" in parse_junit(junit)

def test_coverage_xml_line_hits(tmp_path):
    cov=tmp_path/"coverage.xml"
    cov.write_text('<coverage><packages><package><classes><class><lines><line number="1" hits="1"/><line number="2" hits="0"/></lines></class></classes></package></packages></coverage>')
    assert "50.00%" in parse_coverage(cov)

def test_claude_transport_uses_mocked_http(monkeypatch):
    import json

    from triage.ai import ClaudeProvider
    class Response:
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def read(self): return json.dumps({"content":[{"type":"text","text":"{}"}]}).encode()
    seen={}
    def fake(request,timeout):
        seen["url"]=request.full_url; seen["timeout"]=timeout
        return Response()
    monkeypatch.setattr("triage.ai.urllib.request.urlopen",fake)
    assert ClaudeProvider("mock-key","test-model",3).complete("safe prompt")=="{}"
    assert seen=={"url":"https://api.anthropic.com/v1/messages","timeout":3}

def test_cli_ai_requires_explicit_opt_in_and_key(monkeypatch):
    result=runner.invoke(app,["analyze-file","--file","samples/pytest/test_failure.log","--mode","ai"])
    assert result.exit_code!=0 and "--allow-external-ai" in result.output
    monkeypatch.delenv("ANTHROPIC_API_KEY",raising=False)
    monkeypatch.setattr("triage.ai.load_api_key", lambda name, env_file=None: None)
    result=runner.invoke(app,["analyze-file","--file","samples/pytest/test_failure.log","--mode","ai","--allow-external-ai"])
    assert result.exit_code!=0 and "not configured" in result.output

import pytest

from triage.formats import _simple_yaml


def test_yaml_supported_quoting_comments_and_rules_wrapper():
    parsed=_simple_yaml("""# top comment
rules:
  - pattern: 'ERROR # literal'
    category: test # trailing comment
    severity: high
    remediation: "Inspect # safely" # note
""")
    assert parsed["rules"][0]=={"pattern":"ERROR # literal","category":"test","severity":"high","remediation":"Inspect # safely"}

def test_yaml_supported_bare_sequence_matches_example():
    parsed=_simple_yaml("""- pattern: 'FAIL'
  category: test
  severity: medium
  remediation: 'Review failure.'
""")
    assert parsed["rules"][0]["pattern"]=="FAIL"

@pytest.mark.parametrize("text,reason",[
    ("- pattern: X\n  pattern: Y\n  category: x\n  severity: low\n  remediation: fix\n","duplicate key"),
    ("- pattern: X\n    category: x\n  severity: low\n  remediation: fix\n","indentation"),
    ("- pattern: X\n  category:\n    nested: yes\n  severity: low\n  remediation: fix\n","empty/nested"),
    ("- pattern: &shared X\n  category: x\n  severity: low\n  remediation: fix\n","anchors"),
    ("- pattern: *shared\n  category: x\n  severity: low\n  remediation: fix\n","anchors"),
    ("- pattern: !secret X\n  category: x\n  severity: low\n  remediation: fix\n","anchors"),
    ("- pattern: [X, Y]\n  category: x\n  severity: low\n  remediation: fix\n","collections"),
    ("- pattern: X\n\tcategory: x\n  severity: low\n  remediation: fix\n","tabs"),
])
def test_yaml_unsupported_constructs_fail_clearly(text,reason):
    with pytest.raises(ValueError,match=reason): _simple_yaml(text)

def test_safe_prompt_redacts_report_evidence_and_log():
    from triage.ai import safe_prompt
    from triage.core import analyze

    log = 'Permission denied password=hidden-value'
    prompt = safe_prompt(log, analyze(log, 'token=hidden-source'))
    assert 'hidden-value' not in prompt
    assert 'hidden-source' not in prompt
    assert '[REDACTED]' in prompt
