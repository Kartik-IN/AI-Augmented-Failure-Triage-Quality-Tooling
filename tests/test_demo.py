import json

from scripts.build_demo import build
from triage.dashboard import SAMPLE_NAMES


def test_static_demo_contains_only_precomputed_sample_reports(tmp_path):
    output = build(tmp_path / "site")
    html = (output / "index.html").read_text(encoding="utf-8")
    script = (output / "app.js").read_text(encoding="utf-8")
    data = json.loads((output / "demo-data.json").read_text(encoding="utf-8"))

    assert 'data-demo="true"' in html
    assert "Failure Triage · Recruiter Demo" in html
    assert '<textarea id="log-text" readonly' in html
    assert 'id="log-file" type="file" disabled' in html
    assert '<div class="ai-action" hidden>' in html
    assert 'src="app.js"' in html
    assert "input.readOnly = true" in script
    assert {sample["name"] for sample in data["samples"]} == set(SAMPLE_NAMES)
    disk = next(sample for sample in data["samples"] if sample["name"] == "disk_full.log")
    assert disk["result"]["report"]["finding"]["category"] == "disk_space"
    assert disk["result"]["report"]["mode"] == "offline"
    assert "## Remediation" in disk["result"]["markdown"]
    assert (output / "app.css").is_file()
