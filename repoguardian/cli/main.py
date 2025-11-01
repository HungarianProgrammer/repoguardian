import os
import sys
import json
import shutil
import subprocess
import typer
import requests

from repoguardian.server.main import ReviewRequest

app = typer.Typer(help="RepoGuardian CLI")

# ---------- git helpers ----------
def _git_path() -> str:
    g = shutil.which("git")
    if not g and os.path.exists(r"C:\Program Files\Git\bin\git.exe"):
        g = r"C:\Program Files\Git\bin\git.exe"
    return g or "git"

def _run_git(*args: str) -> str:
    try:
        return subprocess.check_output([_git_path(), *args], text=True, stderr=subprocess.STDOUT)
    except subprocess.CalledProcessError:
        return ""

def git_diff_staged() -> str:
    try:
        subprocess.check_output([_git_path(), "rev-parse", "--is-inside-work-tree"], text=True, stderr=subprocess.DEVNULL)
    except Exception:
        return ""
    return _run_git("diff", "--cached", "-U3")

def combined_diff() -> str:
    staged = _run_git("diff", "--cached", "-U3")
    unstaged = _run_git("diff", "-U3")
    return staged + (("\n" if staged and unstaged else "") + unstaged if unstaged else "")

# ---------- local SARIF (fallback) ----------
_SEVERITY_TO_LEVEL = {
    "minor": "note", "low": "note",
    "medium": "warning", "major": "warning",
    "high": "error", "critical": "error",
}

def _build_sarif_local(findings: list[dict]) -> dict:
    rules_map: dict[str, dict] = {}
    results: list[dict] = []
    for f in findings:
        rule_id = f.get("rule", "unknown")
        level = _SEVERITY_TO_LEVEL.get(f.get("severity", "medium"), "warning")
        file = f.get("file", "unknown")
        line = int(f.get("line", 1))
        message = f.get("message", "")

        if rule_id not in rules_map:
            rules_map[rule_id] = {
                "id": rule_id,
                "shortDescription": {"text": rule_id.replace("/", " ")},
                "fullDescription": {"text": rule_id},
                "defaultConfiguration": {"level": level},
            }

        results.append({
            "ruleId": rule_id,
            "level": level,
            "message": {"text": message},
            "locations": [{
                "physicalLocation": {
                    "artifactLocation": {"uri": file.replace("\\", "/")},
                    "region": {"startLine": line, "startColumn": 1},
                }
            }],
        })

    return {
        "version": "2.1.0",
        "$schema": "https://schemastore.azurewebsites.net/schemas/json/sarif-2.1.0.json",
        "runs": [{
            "tool": {"driver": {"name": "RepoGuardian", "rules": list(rules_map.values())}},
            "results": results,
        }],
    }

# ---------- commands ----------
@app.command()
def review(
    all: bool = typer.Option(False, "--all", help="Analyze staged + unstaged changes"),
    server: str = typer.Option("http://127.0.0.1:8000", help="API base URL"),
):
    """Print JSON findings (no SARIF)."""
    diff = combined_diff() if all else git_diff_staged()
    typer.echo(f"[debug] diff length: {len(diff)}")
    payload = ReviewRequest(diff=diff).model_dump()
    r = requests.post(f"{server}/review", json=payload, timeout=30)
    r.raise_for_status()
    typer.echo(json.dumps(r.json(), indent=2))

@app.command("sarif")
def sarif_cmd(
    out: str = typer.Argument("repoguardian.sarif", help="SARIF output path (positional)"),
    all: bool = typer.Option(False, "--all", help="Analyze staged + unstaged changes"),
    server: str = typer.Option("http://127.0.0.1:8000", help="API base URL"),
):
    """Generate SARIF file and print JSON findings (falls back to local SARIF if server omits it)."""
    diff = combined_diff() if all else git_diff_staged()
    typer.echo(f"[debug] diff length: {len(diff)}")

    payload = ReviewRequest(diff=diff).model_dump()
    r = requests.post(f"{server}/review", json=payload, timeout=30)
    r.raise_for_status()
    data = r.json()

    sarif = data.get("sarif")
    if not sarif:
        sarif = _build_sarif_local(data.get("findings", []))

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(sarif, f, ensure_ascii=False, indent=2)

    count = len(sarif.get("runs", [{}])[0].get("results", [])) if sarif else 0
    typer.secho(f"[sarif] wrote {out} with {count} results", fg=typer.colors.GREEN)
    typer.echo(json.dumps(data, indent=2))

@app.command()
def precommit(
    out: str = typer.Argument(
        ".git/repoguardian.precommit.sarif",
        help="SARIF path (positional)"
    ),
    level: str = typer.Option(
        "high", "--level", "--fail-on", "-l",
        help="Fail on or above this severity: low|medium|high|critical",
        show_default=True,
    ),
    server: str = typer.Option(
        "http://127.0.0.1:8000",
        help="API base URL"
    ),
):
    """
    Pre-commit gate: analyze the staged diff, write SARIF,
    and exit 1 if the worst finding severity meets/exceeds --level.
    """
    # Map severities to an orderable rank
    severity_rank = {
        "low": 0, "minor": 0,
        "medium": 1, "major": 1,
        "high": 2,
        "critical": 3,
    }

    # 1) Get staged diff
    diff = git_diff_staged()
    typer.echo(f"[debug] diff length: {len(diff)}")

    # 2) Call server
    payload = ReviewRequest(diff=diff).model_dump()
    r = requests.post(f"{server}/review", json=payload, timeout=30)
    r.raise_for_status()
    data = r.json()

    # 3) Ensure SARIF is present (fallback to local build)
    sarif = data.get("sarif") or _build_sarif_local(data.get("findings", []))

    # 4) Write SARIF
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(sarif, f, ensure_ascii=False, indent=2)

    count = len(sarif.get("runs", [{}])[0].get("results", [])) if sarif else 0
    typer.secho(f"[sarif] wrote {out} with {count} results", fg=typer.colors.GREEN)

    # 5) Gate on severity threshold
    findings = data.get("findings", [])
    worst = max((severity_rank.get(f.get("severity", "low").lower(), 0) for f in findings), default=0)
    typer.echo(json.dumps(data, indent=2))

    threshold = severity_rank.get(level.lower(), severity_rank["high"])
    if findings and worst >= threshold:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
