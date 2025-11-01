
from typing import List, Dict

_SEVERITY_TO_LEVEL = {
    "low": "note",
    "minor": "note",
    "medium": "warning",
    "major": "warning",
    "high": "error",
    "critical": "error",
}

def build_sarif(findings: List[Dict]) -> Dict:
    """
    Convert our findings into minimal SARIF v2.1.0 (GitHub code scanning compatible).
    Each finding is expected to have: file, line, rule, severity, message.
    """
    rules_map = {}  # ruleId -> rule object
    results = []

    for f in findings:
        rule_id = f.get("rule", "unknown")
        level = _SEVERITY_TO_LEVEL.get(f.get("severity", "medium"), "warning")
        message = f.get("message", "")
        file = f.get("file", "unknown")
        line = int(f.get("line", 1))

        # Collect rules (unique)
        if rule_id not in rules_map:
            rules_map[rule_id] = {
                "id": rule_id,
                "shortDescription": {"text": rule_id.replace("/", " ")[:120]},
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

    sarif = {
        "version": "2.1.0",
        "$schema": "https://schemastore.azurewebsites.net/schemas/json/sarif-2.1.0.json",
        "runs": [{
            "tool": {
                "driver": {
                    "name": "RepoGuardian",
                    "informationUri": "https://example.local/repoguardian",
                    "rules": list(rules_map.values()),
                }
            },
            "results": results,
        }],
    }
    return sarif
