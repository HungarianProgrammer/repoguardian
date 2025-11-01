from typing import List, Dict
import re

PLUS_FILE_RE = re.compile(r'^\+\+\+ b/(.+)$')
DIFF_FILE_RE = re.compile(r'^diff --git a/(.+?) b/(.+)$')
HUNK_RE = re.compile(r'^@@ .* \+(\d+)(?:,\d+)? @@')

def extract_hunks_from_unified_diff(diff_text: str) -> List[Dict]:
    results: List[Dict] = []
    current_file = None
    line_no = 0

    for line in diff_text.splitlines():
        m = DIFF_FILE_RE.match(line)
        if m:
            current_file = m.group(2)
            continue
        m = PLUS_FILE_RE.match(line)
        if m:
            current_file = m.group(1)
            continue
        m = HUNK_RE.match(line)
        if m:
            try:
                line_no = int(m.group(1))
            except Exception:
                line_no = 0
            continue

        if line.startswith('+') and not line.startswith('+++'):
            code = line[1:].lstrip('\ufeff')  # strip UTF-8 BOM if present
            results.append({'file': current_file or 'unknown', 'line': line_no, 'code': code})
            line_no += 1
        elif line.startswith('-'):
            # deletions don't advance new-file line numbers
            pass
        else:
            if current_file is not None:
                line_no += 1
    return results
