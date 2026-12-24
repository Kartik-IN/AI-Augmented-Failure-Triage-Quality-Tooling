"""JUnit failure extraction and Cobertura coverage readings."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_junit_text(text: str) -> str:
    root = ET.fromstring(text)
    rows = []
    for case in root.iter():
        if _local(case.tag) != "testcase":
            continue
        failure = next(
            (item for item in case if _local(item.tag) in {"failure", "error"}), None
        )
        if failure is not None:
            message = (failure.get("message") or failure.text or "test failed").strip()
            rows.append(f"FAILED {case.get('classname', '')}.{case.get('name', '')}: {message}")
    return "\n".join(rows) if rows else "JUnit report: no failures"


def parse_junit(path: Path) -> str:
    return parse_junit_text(path.read_text(encoding="utf-8"))


def parse_coverage(path: Path) -> str:
    root = ET.parse(path).getroot()
    rate = root.get("line-rate")
    if rate is not None:
        percent = float(rate) * 100
    else:
        hits = [
            int(line.get("hits", "0")) for line in root.iter()
            if _local(line.tag) == "line" and line.get("hits") is not None
        ]
        if not hits:
            raise ValueError("coverage XML has no line-rate or line hit records")
        percent = sum(hit > 0 for hit in hits) / len(hits) * 100
    return f"coverage line-rate: {percent:.2f}%"
