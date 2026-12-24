from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    line: int
    text: str
class Finding(BaseModel):
    category: str
    severity: Literal["low", "medium", "high", "critical"]
    confidence: float = Field(ge=0, le=1)
    summary: str
    evidence: list[Evidence]
    remediation: list[str]
class Investigation(BaseModel):
    investigation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    source: str
    mode: Literal["offline", "mock", "ai"] = "offline"
    ai_provider: Literal["none", "claude", "deepseek"] = "none"
    finding: Finding
    ai_validation: str = "not_used"
    human_review: str = "required"

RULES = [
 (r"ModuleNotFoundError|No module named", "dependency", "high", "Install the missing package and pin it in project dependencies."),
 (r"Permission denied|EACCES", "permission", "high", "Check file ownership and least-privilege permissions."),
 (r"Name or service not known|Temporary failure in name resolution|DNS", "network", "high", "Check resolver configuration and network policy."),
 (r"No space left on device|disk full", "disk_space", "critical", "Inspect filesystem usage and safely reclaim or expand capacity."),
 (r"Out of memory|oom-kill|Killed process", "memory", "critical", "Inspect memory limits and workload usage."),
 (r"Connection refused|could not connect to server|database.*unavailable", "database", "high", "Verify database health, endpoint, credentials, and reachability."),
 (r"Failed to start|Main process exited|Unit .* entered failed state", "service_failure", "high", "Inspect service logs, unit configuration, and dependencies."),
 (r"timed out|Timeout", "timeout", "high", "Inspect the stalled dependency before adjusting timeouts."),
 (r"FAILED|AssertionError|assert .*==", "test_failure", "medium", "Reproduce the failing test and add a focused regression assertion."),
 (r"DependencyConflict|ResolutionImpossible|conflicting dependencies", "dependency_conflict", "high", "Resolve incompatible version constraints and lock the verified set."),
 (r"docker.*(exited|failed)|container.*(exited|failed)|Cannot start", "container_startup", "high", "Inspect container logs, image configuration, and runtime dependencies."),
 (r"KeyError|missing configuration|config.*not found", "configuration", "medium", "Validate required configuration and safe defaults."),
 (r"error:|ERROR|Traceback", "build_failure", "medium", "Review the first relevant error and reproduce with the same inputs.")]
def analyze(text: str, source: str = "stdin") -> Investigation:
    if not text.strip(): raise ValueError("input is empty")
    lines=text.splitlines()
    for pattern, category, severity, fix in RULES:
        hits=[Evidence(line=i,text=line[:500]) for i,line in enumerate(lines,1) if re.search(pattern,line,re.IGNORECASE)]
        if hits: return Investigation(source=source,finding=Finding(category=category,severity=severity,confidence=.9,summary=hits[0].text,evidence=hits[:10],remediation=[fix]))
    return Investigation(source=source,finding=Finding(category="unknown",severity="low",confidence=.3,summary="No configured failure signature matched.",evidence=[],remediation=["Review surrounding logs and add a verified rule if appropriate."]))
def markdown(r: Investigation) -> str:
    f=r.finding
    ev="\n".join(f"- Line {e.line}: `{e.text}`" for e in f.evidence) or "- No matching evidence lines"
    fixes="\n".join(f"- {x}" for x in f.remediation)
    return f"# Failure investigation\n\n- ID: `{r.investigation_id}`\n- Timestamp: {r.timestamp}\n- Source: `{r.source}`\n- Mode: **{r.mode}**\n- AI provider: **{r.ai_provider}**\n- Category: **{f.category}**\n- Severity: **{f.severity}**\n- Confidence: {f.confidence:.0%}\n\n## Observation\n\n{f.summary}\n\n## Evidence\n\n{ev}\n\n## Remediation\n\n{fixes}\n\nAI validation: {r.ai_validation}. Human review: {r.human_review}.\n"
def write_report(r: Investigation,path: Path,fmt: str) -> None:
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(r.model_dump_json(indent=2) if fmt=="json" else markdown(r),encoding="utf-8")
def redact(text: str) -> str:
    return re.sub(r"(?i)(api[_-]?key|token|password|secret)(\s*[:=]\s*)[^\s,;]+",r"\1\2[REDACTED]",text)


