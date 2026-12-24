from triage.core import analyze, markdown, redact


def test_module_missing_is_classified_with_line_evidence():
    r=analyze("boot\nModuleNotFoundError: No module named 'x'", "fixture")
    assert r.finding.category == "dependency"
    assert r.finding.evidence[0].line == 2
    assert r.finding.severity == "high"
def test_unknown_is_honestly_low_confidence():
    r=analyze("everything is normal")
    assert r.finding.category == "unknown"
    assert r.finding.confidence < .5


def test_long_smoke_log_finds_late_disk_error():
    from pathlib import Path

    log = Path("samples/deepseek_smoke.log").read_text(encoding="utf-8")
    report = analyze(log, "deepseek_smoke.log")
    assert 4_400 <= len(log) <= 4_600
    assert report.finding.category == "disk_space"
    assert report.finding.evidence[0].line == 37
def test_empty_input_rejected():
    try: analyze(" \n")
    except ValueError as e: assert "empty" in str(e)
    else: assert False

def test_markdown_and_redaction():
    r=analyze("Permission denied")
    assert "permission" in markdown(r)
    assert "[REDACTED]" in redact("api_key=secret-value")
import json
from pathlib import Path

from triage.formats import analyze_with_rules, load_rules, parse_coverage, parse_junit


def test_all_synthetic_categories():
    expected={"python_module_missing.log":"dependency","permission_denied.log":"permission","service_start_failure.log":"service_failure","disk_full.log":"disk_space","oom.log":"memory","dns_failure.log":"network","missing_config.log":"configuration","container_failure.log":"container_startup","dependency_conflict.log":"dependency_conflict","database_failure.log":"database","build_timeout.log":"timeout"}
    for name,category in expected.items():
        report=analyze((Path("samples")/name).read_text(),name)
        assert report.finding.category==category, name

def test_configurable_rule(tmp_path):
    p=tmp_path/"rules.json"; p.write_text(json.dumps([{"pattern":"xyz","category":"custom","severity":"low","remediation":"inspect"}]))
    assert analyze_with_rules("xyz","x",load_rules(p)).finding.category=="custom"
def test_junit_and_coverage_xml(tmp_path):
    j=tmp_path/"j.xml"; j.write_text('<testsuite><testcase classname="a" name="b"><failure message="bad"/></testcase></testsuite>')
    assert "FAILED a.b" in parse_junit(j)
    c=tmp_path/"c.xml"; c.write_text('<coverage line-rate="0.75"/>')
    assert "75.00%" in parse_coverage(c)
def test_ai_citation_validation():
    from triage.ai import validate_ai
    r=analyze("Permission denied")
    assert validate_ai('{"summary":"x","hypotheses":[],"evidence_lines":[1],"steps":[],"confidence":0.8}',r).confidence==.8
    try: validate_ai('{"summary":"x","hypotheses":[],"evidence_lines":[900],"steps":[],"confidence":0.8}',r)
    except ValueError: pass
    else: assert False
