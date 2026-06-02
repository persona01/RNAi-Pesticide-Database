# -*- coding: utf-8 -*-
"""Test skeleton path coverage for diverse query patterns.

Verifies that queries take the skeleton fast path (SQL execution)
instead of falling through to the LLM planner.
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.hybrid_retriever import HybridRetriever
from services.capability_router import CapabilityRouter
from services.plan_skeleton_builder import PlanSkeletonBuilder
from services.trusted_slot_binder import TrustedSlotBinder

retriever = HybridRetriever()
router = CapabilityRouter()
binder = TrustedSlotBinder()
builder = PlanSkeletonBuilder()

# (query, expected_op_keyword, should_be_skeleton)
TEST_CASES = [
    # --- Skeleton path: count ---
    ("How many entries in MIGS?", "count", True),
    ("Count entries by target gene", "count", True),
    # --- Skeleton path: list ---
    ("Show HIGS with High efficiency", "list", True),
    ("Show all MIGS records with Low efficiency", "list", True),
    # --- Skeleton path: distribution ---
    ("What is the distribution of RNA types?", "distribution", True),
    # --- Skeleton path: rank ---
    ("Rank pests by knockdown efficiency", "rank", True),
    ("Show me the top 10 most effective genes", "rank", True),
    ("Which RNA type gives the best knockdown for Bemisia tabaci?", "rank", True),
    # --- Skeleton path: navigate/explain ---
    ("What is RNAi?", "explain", True),
    ("Open the HIGS page", "navigate", True),
    # --- Defect 1 fix: scope_resolver reverse-lookup ---
    ("List all records for Bemisia tabaci", "list", True),
    ("What pests have been tested with hpRNA?", "list", True),
    ("List species in the database", "list", True),
    ("Show records where RNA Length > 100", "list", True),
    ("How many dsRNA entries are there for each pest?", "count", True),
    # --- Defect 2 fix: shape hint without tables ---
    ("Which genes are associated with high knockdown in Lepidoptera?", "compare", True),
    # --- Defect 3 fix: compare aggregations ---
    ("Compare HIGS vs MIGS", "compare", True),
    ("Compare knockdown efficiency between dsRNA and siRNA", "compare", True),
    # --- Expected LLM path (not skeleton) ---
    # Negation-based queries may still fall to LLM.
]


def is_skeleton_path(skeleton):
    op = skeleton.operation.value if hasattr(skeleton.operation, 'value') else str(skeleton.operation)
    tables = len(skeleton.tables)
    agg = len(skeleton.aggregations)
    compare_contract = bool((skeleton.metadata or {}).get("compare_contract"))
    if op in ("navigate", "explain"):
        return True
    if op in ("list", "lookup") and tables:
        return True
    if tables and agg:
        return True
    if tables and compare_contract:
        return True
    return False


def main():
    passed = 0
    failed = 0
    results = []

    for query, expected_op, should_be_skeleton in TEST_CASES:
        decision = router.decide(query)
        ctx = retriever.extract_ctx(query)
        ctx.decision = decision
        capability = router.route(query, ctx.to_hints())
        ctx.decision = capability
        ctx.bound = binder.bind(query, ctx=ctx)
        ctx.signals.frame_operations = decision.operations
        ctx.signals.frame_relations = decision.relations
        ctx.signals.frame_question_type = decision.question_type
        skeleton = builder.build(query, ctx=ctx)

        op = skeleton.operation.value if hasattr(skeleton.operation, 'value') else str(skeleton.operation)
        is_skel = is_skeleton_path(skeleton)
        op_ok = expected_op.lower() in op.lower()
        path_ok = is_skel == should_be_skeleton
        ok = op_ok and path_ok

        if ok:
            passed += 1
            status = "PASS"
        else:
            failed += 1
            status = "FAIL"

        results.append((query, op, is_skel, ok, status))
        print("[%s] op=%-12s skeleton=%-5s expected_op=%-10s expected_skel=%-5s | %s" % (
            status, op, str(is_skel), expected_op, str(should_be_skeleton), query[:55]
        ))

    total = len(TEST_CASES)
    skeleton_count = sum(1 for _, _, skel, _, _ in results if skel)
    print()
    print("=" * 60)
    print("Total: %d, Passed: %d, Failed: %d" % (total, passed, failed))
    print("Skeleton path: %d/%d (%.0f%%)" % (skeleton_count, total, skeleton_count / total * 100))
    print("=" * 60)

    if failed > 0:
        print("\nFailed queries:")
        for query, op, skel, ok, status in results:
            if not ok:
                print("  - %s (op=%s, skeleton=%s)" % (query, op, skel))

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
