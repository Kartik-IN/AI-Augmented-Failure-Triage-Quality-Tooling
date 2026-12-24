"""Validated DeepSeek investigation reports and safe report formatting."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    line: int = Field(ge=1)
    text: str = Field(max_length=500)


class Finding(BaseModel):
    category: str = Field(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_]*$")
    severity: Literal["low", "medium", "high", "critical"]
    confidence: float = Field(ge=0, le=1)
    summary: str = Field(min_length=1, max_length=600)
    evidence: list[Evidence] = Field(max_length=10)
    remediation: list[str] = Field(min_length=1, max_length=5)


class Investigation(BaseModel):
    investigation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    source: str = Field(max_length=100)
    provider: Literal["deepseek"] = "deepseek"
    model: str
    finding: Finding
    human_review: Literal["required"] = "required"


def redact(text: str) -> str:
    """Best-effort masking before transmission and in returned excerpts."""
    text = re.sub(r"(?i)(authorization\s*:\s*bearer\s+)\S+", r"\1[REDACTED]", text)
    return re.sub(
        r"(?i)\b(api[_-]?key|token|password|secret)(\s*[:=]\s*)[^\s,;]+",
        r"\1\2[REDACTED]",
        text,
    )


def _markdown_text(value: str) -> str:
    text = redact(value).replace("\\", "\\\\")
    for mark in ("`", "*", "_", "[", "]", "<", ">"):
        text = text.replace(mark, f"\\{mark}")
    return text.replace("\r", " ").replace("\n", " ")


def markdown(report: Investigation) -> str:
    finding = report.finding
    evidence = "\n".join(
        f"- Line {item.line}: {_markdown_text(item.text)}" for item in finding.evidence
    ) or "- No cited lines"
    remediation = "\n".join(f"- {_markdown_text(step)}" for step in finding.remediation)
    return (
        "# Failure investigation\n\n"
        f"- ID: `{report.investigation_id}`\n"
        f"- Timestamp: {report.timestamp}\n"
        f"- Source: {_markdown_text(report.source)}\n"
        "- Provider: DeepSeek\n"
        f"- Model: {_markdown_text(report.model)}\n"
        f"- Category: **{finding.category}**\n"
        f"- Severity: **{finding.severity}**\n"
        f"- Confidence: {finding.confidence:.0%}\n\n"
        f"## Observation\n\n{_markdown_text(finding.summary)}\n\n"
        f"## Evidence\n\n{evidence}\n\n"
        f"## Remediation\n\n{remediation}\n\n"
        "Human review: required.\n"
    )


def write_report(report: Investigation, path: Path, fmt: str) -> None:
    if fmt not in {"json", "markdown"}:
        raise ValueError("format must be json or markdown")
    path.parent.mkdir(parents=True, exist_ok=True)
    content = report.model_dump_json(indent=2) if fmt == "json" else markdown(report)
    path.write_text(content, encoding="utf-8")
