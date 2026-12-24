from __future__ import annotations

import ast
import os
from pathlib import Path

import typer

from .ai import ClaudeProvider, safe_prompt, validate_ai
from .core import write_report
from .formats import analyze_with_rules, load_rules, parse_coverage, parse_junit

app=typer.Typer(no_args_is_help=True)
@app.command()
def analyze_file(file: Path=typer.Option(...,"--file",exists=True,readable=True), mode: str=typer.Option("offline","--mode"), output: Path=typer.Option(Path("reports/analysis.json"),"--output"), format: str=typer.Option("json","--format"), rules: Path=typer.Option(None,"--rules"), allow_external_ai: bool=typer.Option(False,"--allow-external-ai"), model: str=typer.Option("claude-3-5-sonnet-latest","--model")):
    """Analyze text logs or JUnit XML and write an evidence-linked report."""
    if mode not in {"offline","mock","ai"}: raise typer.BadParameter("mode must be offline, mock, or ai")
    if mode=="ai" and not allow_external_ai: raise typer.BadParameter("AI transmission requires --allow-external-ai")
    if format not in {"json","markdown"}: raise typer.BadParameter("format must be json or markdown")
    try:
        content=parse_junit(file) if file.suffix.lower()==".xml" else file.read_text(encoding="utf-8",errors="replace")
        report=analyze_with_rules(content,str(file),load_rules(rules) if rules else None)
        report.mode=mode
        if mode=="ai":
            key=os.environ.get("ANTHROPIC_API_KEY")
            if not key: raise typer.BadParameter("ANTHROPIC_API_KEY is not configured")
            result=validate_ai(ClaudeProvider(key,model).complete(safe_prompt(content,report)),report)
            report.ai_validation="validated_evidence"
            report.finding.remediation.extend(result.steps)
            report.finding.summary += " AI summary: "+result.summary
        write_report(report,output,format); typer.echo(str(output))
    except (ValueError, OSError) as exc: raise typer.BadParameter(str(exc))
@app.command("validate")
def validate_report(file: Path=typer.Option(...,"--file",exists=True)):
    """Validate report JSON and evidence shape."""
    from .core import Investigation
    report=Investigation.model_validate_json(file.read_text(encoding="utf-8")); typer.echo(f"valid: {report.investigation_id}")
@app.command("quality-check")
def quality_check(path: Path=typer.Option(Path("tests"),"--path",exists=True), strict: bool=typer.Option(False,"--strict")):
    """AST-based heuristic checks; --strict makes policy violations fail."""
    issues=[]
    for f in path.rglob("*.py"):
        try: tree=ast.parse(f.read_text(encoding="utf-8"))
        except (SyntaxError,UnicodeError) as e: issues.append(f"error: {f}: cannot parse: {e}"); continue
        for node in ast.walk(tree):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith("test") and not node.name.startswith("test_"):
                issues.append(f"policy: {f}:{node.lineno}: test should use test_ prefix")
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=="skip":
                reason=node.args[0] if node.args else None
                if not (isinstance(reason,ast.Constant) and isinstance(reason.value,str) and reason.value.strip()): issues.append(f"policy: {f}:{node.lineno}: skip requires an explicit reason")
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                calls=[x for x in ast.walk(node) if isinstance(x,ast.Call) and ((isinstance(x.func,ast.Attribute) and (x.func.attr.startswith("assert") or x.func.attr == "raises")) or (isinstance(x.func,ast.Name) and x.func.id=="raises"))]
                asserts=[x for x in ast.walk(node) if isinstance(x,ast.Assert)]
                if not calls and not asserts: issues.append(f"warning: {f}:{node.lineno}: test may lack assertions")
    for issue in issues: typer.echo(issue)
    if not issues: typer.echo("quality checks passed")
    if strict and any(x.startswith(("policy:", "error:")) for x in issues): raise typer.Exit(1)
@app.command("coverage-check")
def coverage_check(file: Path=typer.Option(...,"--file",exists=True), threshold: float=typer.Option(80.0,"--threshold",min=0,max=100)):
    rate=float(parse_coverage(file).split()[2].rstrip("%")); typer.echo(f"coverage {rate:.2f}% (threshold {threshold:.2f}%)")
    if rate<threshold: raise typer.Exit(1)



