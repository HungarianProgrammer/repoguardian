# RepoGuardian (starter)

Local-LLM code review assistant **starter kit**.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn repoguardian.server.main:app --reload
# in a different shell
python -m repoguardian.cli.main review --staged
```

## Features in this starter
- FastAPI server with `/review` and `/health`
- CLI with `review` (staged diff) and `precommit` command
- Pluggable engines: diff parsing, static tools, LLM (stub)
- Rulepacks (YAML) with defaults in `repoguardian/rules/defaults`
- Pre-commit hook integration (example config below)

## Example `.pre-commit-config.yaml`
```yaml
repos:
- repo: local
  hooks:
  - id: repoguardian
    name: RepoGuardian Pre-commit
    entry: python -m repoguardian.cli.main precommit
    language: system
    pass_filenames: false
```

## Project layout
```
repoguardian/
  server/main.py      # API (FastAPI)
  engine/diff.py      # git diff helpers
  engine/static_tools.py
  engine/llm.py       # adapter for local LLM (stub)
  cli/main.py         # Typer CLI
  rules/defaults/*.yml
```

## Next steps
- Wire an actual local LLM (Ollama / llama.cpp) inside `engine/llm.py`
- Add SARIF export and Monaco-based web UI
- Implement auto-fixers per rule
