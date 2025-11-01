
from __future__ import annotations
import os
import json
import re
import requests
from typing import List, Dict, Any

# --- Config via env, with safe defaults ---
OLLAMA_URL   = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")  # e.g. codellama:7b, qwen2.5-coder:7b
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "120")) # seconds
# num_ctx controls context window; keep under the model’s max
DEFAULT_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "4096"))

# --- Public API expected by server.main ---
def llm_review(hunks: List[Dict[str, Any]],
               ruleset_id: str | None,
               budget_tokens: int) -> List[Dict[str, Any]]:
    """
    Use a local Ollama model to analyze diff hunks and return Finding-like dicts:
    {file, line, rule, severity, message, suggestion, effort}
    """
    if not hunks:
        return []

    prompt = _build_prompt(hunks)
    num_ctx = max(1024, min(DEFAULT_NUM_CTX, int(budget_tokens or DEFAULT_NUM_CTX)))

    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "num_ctx": num_ctx,
                    # Optional speed/quality knobs you can tweak:
                    # "temperature": 0.2,
                    # "top_p": 0.9,
                },
            },
            timeout=OLLAMA_TIMEOUT,
        )
        resp.raise_for_status()
        text = resp.json().get("response", "") or ""
        return _parse_llm_json(text)
    except Exception as e:
        # Fail closed to no LLM findings – keep server responsive even if LLM is down
        # You can log 'e' if you have logging
        return []


# --- Prompt & parsing helpers ---
def _build_prompt(hunks: List[Dict[str, Any]]) -> str:
    """
    Compact prompt that asks for strict JSON. We include only added lines,
    with file+line for targeting. Keep it small for context efficiency.
    """
    # Flatten a small, JSON-like view of hunks for the model:
    snippet_lines = []
    for h in hunks:
        file = h.get("file", "unknown")
        for ln in h.get("lines", []):
            # Expected shape: (line_no, content, kind) or dict equivalent
            if isinstance(ln, (list, tuple)) and len(ln) >= 3:
                line_no, content, kind = ln[0], ln[1], ln[2]
            else:
                line_no = ln.get("line")
                content = ln.get("content", "")
                kind = ln.get("kind")
            if kind == "added":
                # Trim to keep context small
                content = content.rstrip("\n")[:300]
                snippet_lines.append({"file": file, "line": line_no, "text": content})

    examples = {
        "file": "path/to/file.py",
        "line": 10,
        "rule": "security/hardcoded-secret",
        "severity": "major",
        "message": "Hardcoded secret found",
        "suggestion": "Load this from an environment variable or secret store.",
        "effort": "S"
    }

    prompt = f"""You are a strict code reviewer. Analyze the ADDED lines and output ONLY JSON.

SEVERITY allowed: "minor" | "medium" | "major" | "critical".
RULE ids should be short slugs like: "style/print-debug", "style/todo-left", "security/hardcoded-secret".

Return EXACTLY this JSON shape (no prose, no markdown):

{{
  "findings":[
    {{
      "file": "<path>",
      "line": <int>,
      "rule": "<category/slug>",
      "severity": "<minor|medium|major|critical>",
      "message": "<short explanation>",
      "suggestion": "<short fix suggestion or null>",
      "effort": "S"
    }}
  ]
}}

EXAMPLE ITEM (not binding, just format):
{json.dumps(examples, ensure_ascii=False, indent=2)}

Now analyze these added lines:
{json.dumps(snippet_lines, ensure_ascii=False)}
"""
    return prompt


_JSON_RE = re.compile(r"\{.*\}\s*$", re.DOTALL)

def _parse_llm_json(text: str) -> List[Dict[str, Any]]:
    """
    Extract the JSON object from the model text and coerce to findings list.
    We’re defensive: handle fenced code or any leading/trailing chatter.
    """
    # Try common cases: fenced block or trailing JSON blob
    # 1) Strip code fences if present
    cleaned = text.strip()
    if cleaned.startswith("```"):
        # remove first fence
        cleaned = cleaned.split("```", 2)
        cleaned = cleaned[1] if len(cleaned) > 1 else text

    # 2) Greedy match last JSON object
    m = _JSON_RE.search(cleaned)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except Exception:
        return []

    items = data.get("findings", [])
    out: List[Dict[str, Any]] = []
    for f in items:
        try:
            out.append({
                "file":      str(f.get("file", "unknown")),
                "line":      int(f.get("line", 1)),
                "rule":      str(f.get("rule", "llm/observation")),
                "severity":  str(f.get("severity", "medium")).lower(),
                "message":   str(f.get("message", "")).strip()[:500],
                "suggestion": (None if f.get("suggestion") in (None, "") else str(f.get("suggestion"))[:500]),
                "effort":    "S",
            })
        except Exception:
            continue
    return out
