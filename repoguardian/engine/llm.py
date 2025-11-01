from typing import List, Dict

def llm_review(hunks: List[Dict], ruleset_id=None, budget_tokens: int = 2048) -> List[Dict]:
    """Stubbed LLM review. In a real setup, call a local LLM (Ollama/llama.cpp).
    We simulate a single best-practice suggestion when a function grows.
    """
    findings = []
    for h in hunks:
        if len(h['code']) > 120:
            findings.append({
                'file': h['file'],
                'line': h['line'],
                'rule': 'maintainability/long-line',
                'severity': 'low',
                'message': 'Very long line; consider breaking logic for readability.',
                'suggestion': None,
                'effort': 'S',
            })
    return findings
