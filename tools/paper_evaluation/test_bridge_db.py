"""End-to-end check of the bridge against the real database, inside a rolled-back transaction.

Nothing is committed: the submission row and the reader tables are restored by the
rollback, so this only proves the SQL path works.
"""
import json
import sys

sys.path.insert(0, "backend")

from runtime_env import load_backend_env  # noqa: E402

load_backend_env()

from backend_operator.ai_article_search_db import get_ai_article_search_db  # noqa: E402
from services.paper_extraction import bridge  # noqa: E402

SUBMISSION_ID = 1
result = json.load(open("output/paper_extraction_v7/9.json", encoding="utf-8"))

conn = get_ai_article_search_db()
try:
    before = conn.execute(
        "SELECT status, stage, category, prompt_version FROM downstream_reference_submissions "
        "WHERE id = %s", (SUBMISSION_ID,)).fetchone()
    print("before:", dict(before))

    summary = bridge.persist(
        conn, submission_id=SUBMISSION_ID, result=result,
        source_file="9.pdf", file_path="/tmp/9.pdf", mime_type="application/pdf",
        sha256="a" * 64)

    after = conn.execute(
        "SELECT status, stage, category, prompt_version FROM downstream_reference_submissions "
        "WHERE id = %s", (SUBMISSION_ID,)).fetchone()
    print("inside transaction:", dict(after))
    print("summary:", {k: summary[k] for k in ("rows", "entries", "evidence_variants", "projections", "quarantined")})

    entities = conn.execute(
        "SELECT count(*) AS n FROM downstream_reference_evidence_variants WHERE submission_id = %s",
        (SUBMISSION_ID,)).fetchone()
    print("variants written:", entities["n"])
finally:
    conn.rollback()
    restored = conn.execute(
        "SELECT status, stage, category, prompt_version FROM downstream_reference_submissions "
        "WHERE id = %s", (SUBMISSION_ID,)).fetchone()
    print("after rollback:", dict(restored))
    conn.close()
