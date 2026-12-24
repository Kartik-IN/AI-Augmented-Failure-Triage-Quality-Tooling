from __future__ import annotations

import os
from pathlib import Path

import typer

from .ai import ClaudeProvider, DeepSeekProvider, safe_prompt, validate_ai
from .core import write_report
from .formats import analyze_with_rules, load_rules, parse_coverage, parse_junit
from .quality import quality_issues

app=typer.Typer(no_args_is_help=True)
@app.command()
def analyze_file(file: Path=typer.Option(...,"--file",exists=True,readable=True), mode: str=typer.Option("offline","--mode"), output: Path=typer.Option(Path("reports/analysis.json"),"--output"), format: str=typer.Option("json","--format"), rules: Path=typer.Option(None,"--rules"), allow_external_ai: bool=typer.Option(False,"--allow-external-ai"), provider: str=typer.Option("claude","--provider"), model: str | None=typer.Option(None,"--model")):
    """Analyze text logs or JUnit XML and write an evidence-linked report."""
    if mode not in {"offline","mock","ai"}: raise typer.BadParameter("mode must be offline, mock, or ai")
    if mode=="ai" and not allow_external_ai: raise typer.BadParameter("AI transmission requires --allow-external-ai")
    if provider not in {"claude", "deepseek"}: raise typer.BadParameter("provider must be claude or deepseek")
    if format not in {"json","markdown"}: raise typer.BadParameter("format must be json or markdown")
    try:
        content=parse_junit(file) if file.suffix.lower()==".xml" else file.read_text(encoding="utf-8",errors="replace")
        report=analyze_with_rules(content,str(file),load_rules(rules) if rules else None)
        report.mode=mode
        if mode=="ai":
            key_name = "ANTHROPIC_API_KEY" if provider == "claude" else "DEEPSEEK_API_KEY"
            key = os.environ.get(key_name)
            if not key: raise typer.BadParameter(f"{key_name} is not configured")
            selected_model = model or ("claude-3-5-sonnet-latest" if provider == "claude" else "deepseek-flash")
            transport = ClaudeProvider(key,selected_model) if provider == "claude" else DeepSeekProvider(key,selected_model)
            result=validate_ai(transport.complete(safe_prompt(content,report)),report)
            report.ai_provider=provider
            report.ai_validation="validated_evidence"
            report.finding.remediation.extend(result.steps)
            report.finding.summary += " AI summary: "+result.summary
        write_report(report,output,format); typer.echo(str(output))
    except (ValueError, OSError, RuntimeError) as exc: raise typer.BadParameter(str(exc))
@app.command("validate")
def validate_report(file: Path=typer.Option(...,"--file",exists=True)):
    """Validate report JSON and evidence shape."""
    from .core import Investigation
    report=Investigation.model_validate_json(file.read_text(encoding="utf-8")); typer.echo(f"valid: {report.investigation_id}")
@app.command("quality-check")
def quality_check(path: Path=typer.Option(Path("tests"),"--path",exists=True), strict: bool=typer.Option(False,"--strict")):
    """AST-based heuristic checks; --strict makes policy violations fail."""
    issues=quality_issues(path)
    for issue in issues: typer.echo(issue)
    if not issues: typer.echo("quality checks passed")
    if strict and any(x.startswith(("policy:", "error:")) for x in issues): raise typer.Exit(1)
@app.command("coverage-check")
def coverage_check(file: Path=typer.Option(...,"--file",exists=True), threshold: float=typer.Option(80.0,"--threshold",min=0,max=100)):
    rate=float(parse_coverage(file).split()[2].rstrip("%")); typer.echo(f"coverage {rate:.2f}% (threshold {threshold:.2f}%)")
    if rate<threshold: raise typer.Exit(1)

@app.command()
def dashboard(port: int=typer.Option(8765,"--port",min=1,max=65535)):
    """Launch the offline dashboard on 127.0.0.1."""
    from .dashboard import serve

    serve(port)



