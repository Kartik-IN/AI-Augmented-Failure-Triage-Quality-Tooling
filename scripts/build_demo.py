"""Build a static, sample-only recruiter demo with no runtime Python backend."""

from __future__ import annotations

import json
import os
from pathlib import Path
from shutil import copyfile

from triage.core import analyze, markdown
from triage.dashboard import SAMPLE_NAMES, STATIC
from triage.quality import quality_snapshot

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "demo-site"


def build(output: Path = OUTPUT) -> Path:
    output.mkdir(parents=True, exist_ok=True)
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    replacements = {
        'data-demo="false"': 'data-demo="true"',
        '<title>Failure Triage · Local Workbench</title>':
            '<title>Failure Triage · Recruiter Demo</title>',
        'Evidence backed triage for CI, tests, containers and Linux systems. Analyze locally, review the signal, and export a report.':
            'Explore real failure patterns through synthetic CI, test, container and Linux scenarios. Review the evidence and export a sample report.',
        '<h2 id="input-title">Analyze a failure</h2>':
            '<h2 id="input-title">Explore a failure</h2>',
        '<label class="upload" for="log-file">': '<label class="upload" for="log-file" hidden>',
        'id="log-file" type="file"': 'id="log-file" type="file" disabled',
        '<textarea id="log-text" spellcheck="false"': '<textarea id="log-text" readonly spellcheck="false"',
        '<button id="analyze" class="primary" type="button">':
            '<button id="analyze" class="primary" type="button" hidden>',
        '<div class="ai-action">': '<div class="ai-action" hidden>',
        'Paste a failure log here, upload a file, or choose a sample scenario…':
            'Choose a sample scenario to inspect its log and analysis…',
    }
    for old, new in replacements.items():
        if html.count(old) != 1:
            raise ValueError(f"Dashboard template marker was missing or duplicated: {old}")
        html = html.replace(old, new)
    (output / "index.html").write_text(html, encoding="utf-8")
    for filename in ("app.css", "app.js"):
        copyfile(STATIC / filename, output / filename)

    samples = []
    for name in SAMPLE_NAMES:
        text = (ROOT / "samples" / name).read_text(encoding="utf-8")
        report = analyze(text, name)
        samples.append({
            "name": name,
            "text": text,
            "result": {"report": report.model_dump(mode="json"), "markdown": markdown(report)},
        })
    quality = quality_snapshot(ROOT)
    quality["issues"] = [
        issue.replace(str(ROOT) + os.sep, "") for issue in quality["issues"]
    ]
    (output / "demo-data.json").write_text(
        json.dumps({"samples": samples, "quality": quality}, indent=2), encoding="utf-8"
    )
    return output


if __name__ == "__main__":
    print(f"Built static demo: {build()}")
