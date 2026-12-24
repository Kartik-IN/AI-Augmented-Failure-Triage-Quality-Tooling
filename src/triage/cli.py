"""DeepSeek analysis, report validation, and project quality commands."""

from __future__ import annotations

from pathlib import Path

import typer

from .ai import DEFAULT_MODEL, analyze_log, load_api_key
from .core import Investigation, write_report
from .formats import parse_coverage, parse_junit
from .quality import quality_issues

app = typer.Typer(no_args_is_help=True)


@app.command()
def analyze_file(
    file: Path = typer.Option(..., "--file", exists=True, readable=True),
    output: Path = typer.Option(Path("reports/analysis.json"), "--output"),
    format: str = typer.Option("json", "--format"),
    model: str = typer.Option(DEFAULT_MODEL, "--model"),
    allow_external_ai: bool = typer.Option(False, "--allow-external-ai"),
):
    """Send a failure log to DeepSeek and write a validated report."""
    if not allow_external_ai:
        raise typer.BadParameter("DeepSeek transmission requires --allow-external-ai")
    if format not in {"json", "markdown"}:
        raise typer.BadParameter("format must be json or markdown")
    key = load_api_key()
    if not key:
        raise typer.BadParameter("DEEPSEEK_API_KEY is not configured")
    try:
        content = parse_junit(file) if file.suffix.lower() == ".xml" else file.read_text(
            encoding="utf-8", errors="replace"
        )
        report = analyze_log(content, file.name, key, model)
        write_report(report, output, format)
    except (ValueError, RuntimeError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(str(output))


@app.command("validate")
def validate_report(file: Path = typer.Option(..., "--file", exists=True)):
    """Validate report JSON and evidence shape."""
    report = Investigation.model_validate_json(file.read_text(encoding="utf-8"))
    typer.echo(f"valid: {report.investigation_id}")


@app.command("quality-check")
def quality_check(
    path: Path = typer.Option(Path("tests"), "--path", exists=True),
    strict: bool = typer.Option(False, "--strict"),
):
    """AST-based test policy checks; --strict makes violations fail."""
    issues = quality_issues(path)
    for issue in issues:
        typer.echo(issue)
    if not issues:
        typer.echo("quality checks passed")
    if strict and any(item.startswith(("policy:", "error:")) for item in issues):
        raise typer.Exit(1)


@app.command("coverage-check")
def coverage_check(
    file: Path = typer.Option(..., "--file", exists=True),
    threshold: float = typer.Option(80.0, "--threshold", min=0, max=100),
):
    """Check a Cobertura coverage XML line-rate."""
    rate = float(parse_coverage(file).split()[2].rstrip("%"))
    typer.echo(f"coverage {rate:.2f}% (threshold {threshold:.2f}%)")
    if rate < threshold:
        raise typer.Exit(1)


@app.command()
def dashboard(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8765, "--port", min=1, max=65535),
):
    """Run the DeepSeek dashboard with Waitress."""
    from .dashboard import serve

    try:
        serve(host, port)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
