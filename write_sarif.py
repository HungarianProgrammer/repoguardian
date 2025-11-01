# write_sarif.py
import json
import subprocess
import shutil
import requests
from typing import List, Dict

# ---------------- SARIF builder (unchanged from your file) ----------------

_SEVERITY_TO_LEVEL = {
    "minor": "note", "low": "note",
    "medium": "warning", "major": "warning",
    "high": "error", "critical": "error",
}

def build_sarif(findings: List[Dict]) -> Dict:
    rules_map = {}
    results = []
    for f in findings:
        rule_id = f.get("rule","unknown")
        level = _SEVERITY_TO_LEVEL.get(f.get("severity","medium"), "warning")
        file = f.get("file","unknown")
        line = int(f.get("line",1))
        message = f.get("message","")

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
                    "artifactLocation": {"uri": file.replace("\\","/")},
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

# ---------------- client helper ----------------

SERVER = "http://127.0.0.1:8000"
OUT = "repoguardian.sarif"

def git():
    return shutil.which("git") or r"C:\Program Files\Git\bin\git.exe"

def run(*args):
    try:
        return subprocess.check_output([git(), *args], text=True)
    except Exception:
        return ""

# Combine staged + unstaged
diff = run("diff", "--cached", "-U3") + run("diff", "-U3")
payload = {"diff": diff, "ruleset_id": None, "mode": "incremental", "budget_tokens": 4096}

# Ask server for review (server now always includes 'sarif')
r = requests.post(
    f"{SERVER}/review",
    json=payload,
    timeout=30,
)
r.raise_for_status()
data = r.json()

# Prefer server SARIF; if absent, build locally from findings
sarif = data.get("sarif")
if not sarif:
    sarif = build_sarif(data.get("findings", []))

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(sarif, f, ensure_ascii=False, indent=2)

count = len(sarif.get("runs", [{}])[0].get("results", [])) if sarif else 0
print(f"[sarif] wrote {OUT} with {count} results")
print(json.dumps(data, indent=2))
