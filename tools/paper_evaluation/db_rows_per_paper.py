"""Database row count for each fixture paper, read from the rebuilt database."""
import difflib
import json
import re
import subprocess

import fitz


def psql(sql: str) -> str:
    out = subprocess.run(
        ["docker", "exec", "-i", "rnai-postgres", "psql", "-U", "rnai_app",
         "-d", "rnai_prod", "-t", "-A", "-c", sql],
        capture_output=True, text=True, encoding="utf-8")
    return out.stdout


def norm(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


sql = ('select json_build_object(\'ref\', "Reference", \'n\', count(*)) '
       'from others group by "Reference";')
references = {}
for line in psql(sql).splitlines():
    if not line.strip():
        continue
    item = json.loads(line)
    references[norm(item["ref"])] = (item["ref"], item["n"])

print("distinct references in db:", len(references))
for paper in (1, 3, 5, 7, 9):
    document = fitz.open(f"data/fixtures/ai_reader/{paper}.pdf")
    head = norm((document.metadata or {}).get("title") or "")
    best = difflib.get_close_matches(head, list(references), n=1, cutoff=0.6)
    if not best:
        print(f"p{paper}: 0 rows (no matching reference)")
        continue
    title, count = references[best[0]]
    print(f"p{paper}: {count} rows | {title[:72]}")
