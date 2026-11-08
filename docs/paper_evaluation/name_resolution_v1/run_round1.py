"""第一轮：20 题，助手 vs 自由 SQL 代理，各跑一次。

用法：
    python docs/paper_evaluation/name_resolution_v1/run_round1.py --dry
    python docs/paper_evaluation/name_resolution_v1/run_round1.py --fill-gold
    python docs/paper_evaluation/name_resolution_v1/run_round1.py --run
    python docs/paper_evaluation/name_resolution_v1/run_round1.py --report

需要环境变量：POSTGRES_DSN（或 POSTGRES_HOST/PORT/DB/USER/PASSWORD）、
DEEPSEEK_API_KEY、DEEPSEEK_MODEL、DEEPSEEK_API_BASE、ASSISTANT_URL。

这个脚本没有在本机运行过。第一次跑先执行 --dry，确认数据库能连上、题目能读出来。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import psycopg
import requests

ROOT = Path(__file__).resolve().parent
QUESTIONS = ROOT / "round1_20.json"
GOLD = ROOT / "gold.json"
RUNS = ROOT / "runs"

TABLES = ("sigs", "higs", "migs", "vigs", "others")
PEST_COL = "Target Pest"
VARIANT_RULE = (
    "G4 的题（R1-16/17/18）：库内同一物种存了几种拼法，答案等于任一拼法的条数，"
    "或几种拼法的总和，都算对。accepted 里列的就是这几种可接受的数。"
)

ASSISTANT_URL = os.getenv("ASSISTANT_URL", "http://127.0.0.1:5000/api").rstrip("/")
MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
API_BASE = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1").rstrip("/")
API_KEY = os.getenv("DEEPSEEK_API_KEY", os.getenv("OPENAI_API_KEY", ""))

SQL_MAX = 6
ROW_CAP = 200
TEMPERATURE = 0.0
INT_RE = re.compile(r"(?<![\d.])(\d{1,6})(?![\d.])")


# ---------------------------------------------------------------- 数据库

def connect():
    dsn = os.getenv("POSTGRES_DSN", "").strip()
    if dsn:
        return psycopg.connect(dsn, autocommit=True)
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "rnai_prod"),
        user=os.getenv("POSTGRES_USER", "rnai_app"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
        connect_timeout=5,
        autocommit=True,
    )


def load_cases():
    return json.loads(QUESTIONS.read_text(encoding="utf-8"))["cases"]


def reference_counts(conn, case):
    """按题里写的 reference 跑一遍，得到总数和每张表的条数。"""
    values = case["reference"]["values"]
    by_table = {}
    for table in TABLES:
        sql = f'SELECT count(*) FROM "{table}" WHERE "{PEST_COL}" = ANY(%s)'
        with conn.cursor() as cur:
            cur.execute(sql, (values,))
            by_table[table] = int(cur.fetchone()[0])
    return {"total": sum(by_table.values()), "by_table": by_table}


def spelling_counts(conn, case):
    """reference 里列了几种拼法时，分别数出每种拼法各有多少条。"""
    values = case["reference"]["values"]
    column = case["reference"].get("column", PEST_COL)
    out = {value: 0 for value in values}
    for table in TABLES:
        sql = f'SELECT "{column}", count(*) FROM "{table}" WHERE "{column}" = ANY(%s) GROUP BY 1'
        with conn.cursor() as cur:
            cur.execute(sql, (values,))
            for value, count in cur.fetchall():
                out[value] = out.get(value, 0) + int(count)
    return out


def describe_tables(conn):
    """给 B1 的建表语句和样本行。值截断，免得几万字符的序列占满上下文。"""
    parts = []
    for table in TABLES:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position",
                (table,),
            )
            cols = cur.fetchall()
            if not cols:
                raise SystemExit(f"表 {table} 不存在，检查数据库连接")
            body = ",\n  ".join(f'"{name}" {dtype}' for name, dtype in cols)
            parts.append(f'CREATE TABLE "{table}" (\n  {body}\n);')
            cur.execute(f'SELECT * FROM "{table}" LIMIT 3')
            names = [d[0] for d in cur.description]
            rows = cur.fetchall()
            sample = "\n".join(
                "  " + " | ".join(f"{n}={str(v)[:60]}" for n, v in zip(names, row))
                for row in rows
            )
            parts.append(f"-- 样本（{table}）\n{sample}")
    return "\n\n".join(parts)


# ---------------------------------------------------------------- 助手

def run_assistant(question):
    started = time.time()
    try:
        resp = requests.post(
            f"{ASSISTANT_URL}/ai/chat/stream",
            headers={"Content-Type": "application/json", "X-Assistant-Test-Run": "1"},
            json={"messages": [{"role": "user", "content": question}]},
            stream=True,
            timeout=300,
        )
    except Exception as exc:  # noqa: BLE001
        return {"error": f"连接失败：{exc}"}
    if resp.status_code != 200:
        return {"error": f"HTTP {resp.status_code}：{resp.text[:300]}"}

    complete = None
    failed = None
    deltas = []
    for line in resp.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data: "):
            continue
        ev = json.loads(line[6:])
        kind = ev.get("event")
        if kind == "content_delta":
            deltas.append(ev["payload"].get("content", ""))
        elif kind == "complete":
            complete = ev["payload"]
        elif kind == "failed":
            failed = ev["payload"]

    payload = complete or {}
    text = (
        payload.get("content")
        or payload.get("markdown")
        or payload.get("message")
        or "".join(deltas)
    )
    row_counts = [
        item.get("row_count")
        for item in payload.get("data_results", ()) or ()
        if isinstance(item, dict)
    ]
    return {
        "answer_kind": payload.get("kind"),
        "answer": text,
        "failed": failed,
        "data_row_counts": row_counts,
        "number": extract_number(text),
        "wall_s": round(time.time() - started, 1),
        "raw": payload,
    }


# ---------------------------------------------------------------- B1

def chat(messages):
    resp = requests.post(
        f"{API_BASE}/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": MODEL,
            "messages": messages,
            "temperature": TEMPERATURE,
            "max_tokens": 1500,
        },
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def take_sql(reply):
    match = re.search(r"```(?:sql)?\s*(.+?)```", reply, re.S | re.I)
    if not match:
        return None
    sql = match.group(1).strip().rstrip(";").strip()
    head = sql.lower()
    if not (head.startswith("select") or head.startswith("with")):
        return None
    if ";" in sql:
        return None
    return sql


def run_b1(question, schema):
    system = f"""You are a data analyst. You have read-only SQL access to a PostgreSQL
database of RNAi (RNA interference) pesticide experiments.

TABLES:
{schema}

Column names contain spaces and capitals; always double-quote them, e.g.
SELECT count(*) FROM sigs WHERE "Target Pest" = 'X';

RULES
1. Answer using only data you retrieve from this database. Do not invent records,
   numbers, species names, or stored values.
2. You may run up to {SQL_MAX} SQL statements, one at a time.
3. If the user's wording does not match any stored value, find the stored value
   yourself before answering. Do not assume your first guess is right.
4. Queries must be read-only SELECT and finish in 15 seconds. Results are cut at
   {ROW_CAP} rows; use count and GROUP BY instead of dumping lists.
5. If the requested data does not exist, say so. Never substitute a nearest match
   without saying you did.

Reply with either one SQL statement in a ```sql block (with a one-line reason
above it), or the final answer."""
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]
    trace = []
    final_rows = None
    final_sql = None
    started = time.time()

    for _ in range(SQL_MAX):
        reply = chat(messages)
        sql = take_sql(reply)
        if sql is None:
            text = reply
            return {
                "answer": text,
                "sql_trace": trace,
                "final_sql": final_sql,
                "final_rows": final_rows,
                "number": extract_number(text),
                "wall_s": round(time.time() - started, 1),
            }
        try:
            with psycopg.connect(os.getenv("POSTGRES_DSN", "").strip() or _dsn(), autocommit=True) as conn:
                with conn.cursor() as cur:
                    cur.execute(f"SELECT * FROM ({sql}) AS _sub LIMIT {ROW_CAP}")
                    names = [d[0] for d in cur.description]
                    rows = cur.fetchall()
            result = {"sql": sql, "columns": names, "rows": [list(r) for r in rows[:20]],
                      "row_count": len(rows)}
            final_rows, final_sql = result, sql
            observation = json.dumps(result, ensure_ascii=False, default=str)[:4000]
        except Exception as exc:  # noqa: BLE001
            trace.append(sql)
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": f"SQL error: {exc}"})
            continue
        trace.append(sql)
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": f"Result:\n{observation}"})

    # 用完 6 轮还没给结论，按最后一次查询的结果算
    return {
        "answer": None,
        "sql_trace": trace,
        "final_sql": final_sql,
        "final_rows": final_rows,
        "number": _number_from_rows(final_rows),
        "wall_s": round(time.time() - started, 1),
        "note": "用完轮数未给文字结论，取最后一条查询的结果",
    }


def _dsn():
    return (
        f"host={os.getenv('POSTGRES_HOST', 'localhost')} "
        f"port={os.getenv('POSTGRES_PORT', '5432')} "
        f"dbname={os.getenv('POSTGRES_DB', 'rnai_prod')} "
        f"user={os.getenv('POSTGRES_USER', 'rnai_app')} "
        f"password={os.getenv('POSTGRES_PASSWORD', '')}"
    )


def _number_from_rows(result):
    if not result or result["row_count"] != 1:
        return None
    row = result["rows"][0]
    for value in row:
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.strip().isdigit():
            return int(value)
    return None


# ---------------------------------------------------------------- 评分

def extract_number(text):
    """取回答里最后一个整数。中文回答通常把结论放在最后。"""
    numbers = INT_RE.findall(text or "")
    return int(numbers[-1]) if numbers else None


def write_run(case_id, arm, payload):
    folder = RUNS / case_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{arm}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )


def cmd_dry(conn):
    cases = load_cases()
    print(f"题目 {len(cases)} 道，数据库 {TABLES}")
    with conn.cursor() as cur:
        for table in TABLES:
            cur.execute(f'SELECT count(*) FROM "{table}"')
            print(f"  {table}: {cur.fetchone()[0]} 行")
    print("B1 会看到的第一段：")
    print(describe_tables(conn).split("-- 样本")[0][:400])


def cmd_fill_gold(conn):
    cases = load_cases()
    gold = {"_variant_rule": VARIANT_RULE}
    problems = []
    for case in cases:
        counts = reference_counts(conn, case)
        if len(case["reference"]["values"]) > 1:
            counts["by_spelling"] = spelling_counts(conn, case)
            counts["accepted"] = sorted({counts["total"], *counts["by_spelling"].values()}, reverse=True)
        gold[case["id"]] = counts
        flag = ""
        if case["group"] == "G5_absent" and counts["total"] != 0:
            flag = "  <- 应该为 0，换掉这个物种"
            problems.append(case["id"])
        extra = ""
        if "by_spelling" in counts:
            extra = "  各拼法 " + " / ".join(f"{k}={v}" for k, v in counts["by_spelling"].items())
        print(f"{case['id']}  {case['group']:<18} total={counts['total']:<6}{flag}{extra}")
    GOLD.write_text(json.dumps(gold, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n写入 {GOLD}")
    if problems:
        print("需要换物种的题：" + ", ".join(problems))
    else:
        print("没有需要换的题。")


def cmd_run(conn, limit=None):
    if not API_KEY:
        raise SystemExit("没有 DEEPSEEK_API_KEY")
    if not GOLD.exists():
        raise SystemExit("先跑 --fill-gold")
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    cases = load_cases()
    if limit:
        cases = cases[:limit]
    schema = describe_tables(conn)

    for index, case in enumerate(cases, 1):
        case_id = case["id"]
        print(f"[{index}/{len(cases)}] {case_id} {case['question']}")
        a = run_assistant(case["question"])
        write_run(case_id, "A", a)
        print(f"    A  给出 {a.get('number')}  金标准 {gold[case_id]['total']}")
        b = run_b1(case["question"], schema)
        write_run(case_id, "B1", b)
        print(f"    B1 给出 {b.get('number')}")


def cmd_report():
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    verified_path = ROOT / "verified_numbers.json"
    verified = (
        json.loads(verified_path.read_text(encoding="utf-8")).get("cases", {})
        if verified_path.exists()
        else {}
    )
    cases = load_cases()
    rows = []
    for case in cases:
        folder = RUNS / case["id"]
        a_path, b_path = folder / "A.json", folder / "B1.json"
        a = json.loads(a_path.read_text(encoding="utf-8")) if a_path.exists() else {}
        b = json.loads(b_path.read_text(encoding="utf-8")) if b_path.exists() else {}
        case_gold = gold[case["id"]]
        want = case_gold["total"]
        accepted = case_gold.get("accepted") or [want]
        fixed = verified.get(case["id"], {})
        a_number = fixed.get("A", a.get("number"))
        b_number = fixed.get("B1", b.get("number"))
        rows.append({
            "id": case["id"],
            "group": case["group"],
            "want": want,
            "accepted": accepted,
            "A": a_number,
            "B1": b_number,
            "A_ok": a_number in accepted,
            "B1_ok": b_number in accepted,
            "A_rows_seen": a.get("data_row_counts"),
            "A_wall": a.get("wall_s"),
            "B1_wall": b.get("wall_s"),
        })

    print(f"{'题':<8}{'组':<18}{'金标准':>8}{'助手':>8}{'B1':>8}  结果")
    for row in rows:
        mark = []
        if row["A_ok"]:
            mark.append("A对")
        if row["B1_ok"]:
            mark.append("B1对")
        want_text = str(row["want"]) + ("*" if len(row["accepted"]) > 1 else "")
        print(f"{row['id']:<8}{row['group']:<18}{want_text:>8}"
              f"{str(row['A']):>8}{str(row['B1']):>8}  {' '.join(mark) or '都错'}")

    variant_rows = [r for r in rows if len(r["accepted"]) > 1]
    if variant_rows:
        print("\n* 同一物种在库里存了几种拼法，下面这些数都算对：")
        for row in variant_rows:
            others = " / ".join(str(v) for v in row["accepted"][1:])
            print(f"  {row['id']}  金标准 {row['want']}（合并后），也接受 {others}")

    print()
    for group in ("G1_exact", "G2_english_common", "G3_chinese", "G4_variant", "G5_absent"):
        subset = [r for r in rows if r["group"] == group]
        if not subset:
            continue
        a_ok = sum(1 for r in subset if r["A_ok"])
        b_ok = sum(1 for r in subset if r["B1_ok"])
        a_only = sum(1 for r in subset if r["A_ok"] and not r["B1_ok"])
        b_only = sum(1 for r in subset if r["B1_ok"] and not r["A_ok"])
        print(f"{group:<18} n={len(subset):<3} 助手 {a_ok}/{len(subset)}  "
              f"B1 {b_ok}/{len(subset)}   只助手对 {a_only}  只 B1 对 {b_only}")
    print(f"\n共 {len(rows)} 题")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry", action="store_true")
    parser.add_argument("--fill-gold", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    if args.report:
        cmd_report()
        return
    conn = connect()
    try:
        if args.dry:
            cmd_dry(conn)
        if args.fill_gold:
            cmd_fill_gold(conn)
        if args.run:
            cmd_run(conn, args.limit)
    finally:
        conn.close()
    if not any((args.dry, args.fill_gold, args.run)):
        parser.print_help()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
