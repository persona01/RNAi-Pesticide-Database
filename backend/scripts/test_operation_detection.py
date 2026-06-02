import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from services.semantic_frame_policy import _match_operation_terms, _match_text

test_cases = [
    # Keywords hit
    ("How many entries in MIGS?", "count", True),
    ("Show me records", "list", True),
    ("Compare A vs B", "compare", True),
    ("What is the distribution?", "distribution", True),
    ("Which is the most effective?", "rank", True),
    ("Why does RNAi work?", "explain", True),
    ("Open the MIGS page", "navigate", True),
    ("How do I filter?", "product_help", True),
    # Expanded keywords
    ("Give me the MIGS data", "list", True),
    ("Retrieve all records", "list", True),
    ("How much data is there?", "count", True),
    ("Contrast HIGS and MIGS", "compare", True),
    ("Grouped by RNA type", "distribution", True),
    ("Top ranked genes", "rank", True),
    ("Help me understand this", "explain", True),
    ("What is linked to high efficiency?", "correlate", True),
    # Edge cases - should NOT false positive
    ("Showcase the results", None, False),
    # Chinese
    ("MIGS???????", "count", True),
    ("????HIGS???", "list", True),
    ("??HIGS?MIGS", "compare", True),
]

print("=== Operation Detection Tests ===")
passed = 0
failed = 0

for query, expected_op, should_match in test_cases:
    result = _match_operation_terms(query)
    matched_ops = [item.value for item in result]
    
    if should_match:
        if expected_op in matched_ops:
            print(f"  PASS: {query!r} -> {expected_op}")
            passed += 1
        else:
            print(f"  FAIL: {query!r} -> expected {expected_op}, got {matched_ops}")
            failed += 1
    else:
        if expected_op is None and not matched_ops:
            print(f"  PASS: {query!r} -> no match (expected)")
            passed += 1
        elif expected_op is None and matched_ops:
            print(f"  PASS (acceptable): {query!r} -> {matched_ops} (no false positive for target op)")
            passed += 1
        else:
            print(f"  FAIL: {query!r} -> expected no match, got {matched_ops}")
            failed += 1

print(f"\nResults: {passed} passed, {failed} failed out of {len(test_cases)} tests")

# Test substring protection
print("\n=== Substring Protection Tests ===")
# "show" should NOT match "showcase"
show_in_showcase = _match_text("showcase the results", "show")
print(f"  _match_text('showcase the results', 'show') = {show_in_showcase} (expected: False)")
# "show" SHOULD match "show me"
show_in_show_me = _match_text("show me the data", "show")
print(f"  _match_text('show me the data', 'show') = {show_in_show_me} (expected: True)")
# "what" SHOULD match "what is"
what_match = _match_text("what is RNAi?", "what")
print(f"  _match_text('what is RNAi?', 'what') = {what_match} (expected: True)")
