from fastapi import FastAPI
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

from repoguardian.engine.diff import extract_hunks_from_unified_diff
from repoguardian.engine.static_tools import run_static_tools
from repoguardian.engine.llm import llm_review
from repoguardian.engine.sarif import build_sarif

app = FastAPI(title="RepoGuardian", version="0.1.0")

# ==== Models ====

class ReviewRequest(BaseModel):
    diff: str
    ruleset_id: Optional[str] = None
    mode: str = "incremental"
    budget_tokens: int = 4096

class Finding(BaseModel):
    file: str
    line: int
    rule: str
    severity: str
    message: str
    suggestion: Optional[str] = None
    effort: str = "S"

class ReviewResponse(BaseModel):
    findings: List[Finding]
    stats: Dict[str, Any]
    sarif: Dict[str, Any]  # always included

# ==== Endpoints ====

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/review", response_model=ReviewResponse)
def review(req: ReviewRequest):
    # 1) Parse diff
    hunks = extract_hunks_from_unified_diff(req.diff)

    # 2) Static tools
    static_findings = run_static_tools(hunks, req.ruleset_id)

    # 3) LLM pass (optional/stub)
    llm_findings = llm_review(hunks, req.ruleset_id, req.budget_tokens)

    # 4) Merge & dedupe
    merged: Dict[str, Dict[str, Any]] = {}
    for f in static_findings + llm_findings:
        key = f"{f['file']}:{f['line']}:{f['rule']}"
        if key not in merged:
            merged[key] = f

    findings_models = [Finding(**f) for f in merged.values()]

    # 5) Stats
    touched_files = {h['file'] for h in hunks} if hunks else set()
    stats = {
        "files_touched": len(touched_files),
        "hunks": len(hunks),
        "cost": {"tokens": min(req.budget_tokens, 1024), "cpu_ms": 50},
    }

    # 6) SARIF: always include (supports Pydantic v1/v2)
    to_dict = (lambda m: m.model_dump()) if hasattr(Finding, "model_fields") else (lambda m: m.dict())
    sarif = build_sarif([to_dict(f) for f in findings_models])

    return ReviewResponse(findings=findings_models, stats=stats, sarif=sarif)
