# -*- coding: utf-8 -*-
with open("backend/services/answer_summarizer.py", "r", encoding="utf-8") as f:
    content = f.read()

if '_OBVIOUS_CLARIFICATION_RE = re.compile' in content:
    print("Pattern already defined")
else:
    marker = '    re.IGNORECASE,\n)\n\n\n'
    idx = content.find(marker)
    if idx >= 0:
        insert_at = idx + len(marker)
        pattern = '''# High-confidence clarification-style patterns used as a safety net filter.
# Only catches the most obvious cases; the LLM-based executability check is
# the primary gate.
_OBVIOUS_CLARIFICATION_RE = re.compile(
    r"(?:"
    r"(?:Which|What) .+ are you (?:interested|looking)"
    r"|(?:Do you|Would you|Should I) (?:want|like|prefer)"
    r"|(?:e\\.g\\.|for example| such as)\\s*,"
    r")",
    re.IGNORECASE,
)


'''
        content = content[:insert_at] + pattern + content[insert_at:]
        with open("backend/services/answer_summarizer.py", "w", encoding="utf-8") as f:
            f.write(content)
        print("Pattern added")
    else:
        print("Marker not found")
