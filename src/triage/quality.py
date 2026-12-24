"""Read local test artifacts and inspect test source without running tests."""

from __future__ import annotations

import ast
import xml.etree.ElementTree as ET
from pathlib import Path


def quality_issues(path: Path) -> list[str]:
    issues: list[str] = []
    for file in sorted(path.rglob("*.py")):
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeError) as exc:
            issues.append(f"error: {file}: cannot parse: {exc}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("test") and not node.name.startswith("test_"):
                    issues.append(f"policy: {file}:{node.lineno}: test should use test_ prefix")
                if node.name.startswith("test_"):
                    calls = [
                        item for item in ast.walk(node)
                        if isinstance(item, ast.Call)
                        and (
                            isinstance(item.func, ast.Attribute)
                            and (item.func.attr.startswith("assert") or item.func.attr == "raises")
                            or isinstance(item.func, ast.Name) and item.func.id == "raises"
                        )
                    ]
                    if not calls and not any(isinstance(item, ast.Assert) for item in ast.walk(node)):
                        issues.append(f"warning: {file}:{node.lineno}: test may lack assertions")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "skip":
                reason = node.args[0] if node.args else None
                if not (
                    isinstance(reason, ast.Constant)
                    and isinstance(reason.value, str)
                    and reason.value.strip()
                ):
                    issues.append(f"policy: {file}:{node.lineno}: skip requires an explicit reason")
    return issues


def quality_snapshot(root: Path) -> dict:
    """Return available results; missing artifacts are represented as unavailable."""
    tests = root / "tests"
    issues = quality_issues(tests) if tests.is_dir() else []
    result: dict = {
        "test_files": len(list(tests.rglob("test_*.py"))) if tests.is_dir() else 0,
        "issues": issues,
        "coverage_percent": None,
        "test_results": None,
    }
    coverage_file = root / "coverage.xml"
    if coverage_file.is_file():
        from .formats import parse_coverage

        try:
            result["coverage_percent"] = float(parse_coverage(coverage_file).split()[-1][:-1])
        except (ET.ParseError, ValueError, OSError):
            result["issues"].append("warning: coverage.xml could not be read")
    junit_file = root / "junit.xml"
    if junit_file.is_file():
        try:
            xml = ET.parse(junit_file).getroot()
            suites = [xml] if xml.tag.rsplit("}", 1)[-1] == "testsuite" else [
                child for child in xml if child.tag.rsplit("}", 1)[-1] == "testsuite"
            ]
            result["test_results"] = {
                key: sum(int(suite.get(key, "0")) for suite in suites)
                for key in ("tests", "failures", "errors", "skipped")
            }
        except (ET.ParseError, ValueError, OSError):
            result["issues"].append("warning: junit.xml could not be read")
    return result
