
from typing import List, Dict

# Simple rule: flag obvious TODOs and print statements as low-hanging fruit
def run_static_tools(hunks, ruleset):
    findings = []
    for h in hunks:
        
        code = h["code"].lstrip("\ufeff")

        if "TODO" in code:
            findings.append({
                "file": h["file"],
                "line": h["line"],
                "rule": "style/todo-left",
                "severity": "minor",
                "message": "TODO left in code",
            })

        if "print(" in code:
            findings.append({
                "file": h["file"],
                "line": h["line"],
                "rule": "style/print-debug",
                "severity": "minor",
                "message": "Debug print statement found",
            })

        if "password=" in code or "API_KEY" in code:
            findings.append({
                "file": h["file"],
                "line": h["line"],
                "rule": "security/hardcoded-secret",
                "severity": "major",
                "message": "Hardcoded secret found",
            })

    return findings

