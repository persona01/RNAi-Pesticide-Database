"""Score the new extraction path on three independent dimensions.

1. Facts found      — of the gold facts, how many appear in the extraction.
2. Entries correct  — of the extracted rows, how many describe a real entry
                      (judged by a model when --judge is given).
3. Traceability     — of the values that carry a position, how many pass the
                      mechanical check against the page text.

The three scores never share a denominator, so they cannot be averaged into one
number by accident.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPO_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

DEFAULT_GOLD = REPO_ROOT / "docs" / "paper_evaluation" / "ai_reader_gpt56_luna_v4r2_20260729" / "gold"

# gold semantic class -> the column the value should appear in
CLASS_COLUMN = {
    "target_pest": "Target Pest",
    "pest_developmental_stage": "Pest Developmental Stage",
    "target_gene": "Target Gene",
    "rna_type": "RNA Type",
    "rna_sequence": "RNA Pesticide sequence",
    "rna_length": "RNA Length",
    "rna_production_method": "RNA Production Method",
    "gene_function": "Gene Function",
    "duration": "Duration",
    "treatment_duration": "Duration",
    "dosage": "Dosage",
    "delivery_material": "Delivery Material",
    "feeding_material": "Feeding Material",
    "application_method": "Application Method",
    "phenotype": "Phenotype",
    "phenotypic_result": "Phenotypic Result",
    "pest_phenotype_result": "Phenotypic Result",
    "phenotype_efficacy": "Phenotypic Result",
    "dosage_result": "Phenotypic Result",
    "plant_phenotype": "Phenotypic Result",
    "pest_molecular_response": "Relative mRNA Level",
    "relative_mrna_level": "Relative mRNA Level",
}


def norm(value: str) -> str:
    text = str(value or "").casefold().replace("\u00b5", "\u03bc").replace("\u00ad", "")
    text = text.replace("\u2212", "-")
    text = re.sub(r"\s*%\s*", "%", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def fact_values(fact: dict) -> tuple[list[str], str]:
    """Return candidate value strings and the gold class of one fact."""
    kind = (fact.get("semantic_fact_class") or fact.get("semantic_class")
            or fact.get("physical_column") or "")
    values = []
    for key in ("normalized_value", "canonical_value"):
        if fact.get(key):
            values.append(str(fact[key]))
    for key in ("accepted_variants", "preferred_public_fields"):
        raw = fact.get(key)
        if isinstance(raw, list):
            values.extend(str(item) for item in raw if item)
    return values, str(kind)


def row_cell_text(row: dict, column: str | None) -> str:
    record = row.get("record") or {}
    if column and column in record:
        return norm(record[column])
    return norm(" ".join(str(value) for value in record.values()))


STAGE_WORDS = {
    "egg": "egg",
    "nymph": "larva/nymph",
    "larva": "larva/nymph",
    "larval": "larva/nymph",
    "pupa": "pupa",
    "pupal": "pupa",
    "adult": "adult",
}

# Gold facts whose value is an evaluator's summary of the study design rather than
# the content of a database cell. Counted separately, never silently dropped.
DESIGN_SUMMARY_CLASSES = {"rna_construct_length", "formulation_status", "treatment_target_binding"}


def value_variants(value: str) -> list[str]:
    """Candidate spellings of one gold value: full form, parenthetical abbreviation, and numbers."""
    out = {norm(value)}
    for inside in re.findall(r"\(([^)]+)\)", value):
        out.add(norm(inside))
    out.add(norm(re.sub(r"\([^)]*\)", " ", value)))
    return [item for item in out if item]


def fact_matches(value: str, cell_text: str, kind: str) -> bool:
    """Does one gold value appear in this cell, allowing the obvious spellings?"""
    if not cell_text:
        return False
    for candidate in value_variants(value):
        if len(candidate) >= 4 and (candidate in cell_text or cell_text in candidate):
            return True
        if len(candidate) < 4 and candidate == cell_text:
            return True
    numbers = re.findall(r"\d+(?:\.\d+)?", value)
    if numbers and all(number in cell_text for number in numbers) and len(numbers) <= 4:
        if re.search(r"%|\d\s*(?:bp|μg|ng|mg|µg|days?|hours?|h|d)\b", value, re.IGNORECASE):
            return True
    if kind.casefold() == "pest_developmental_stage":
        for word, stage in STAGE_WORDS.items():
            if word in value.casefold() and stage in cell_text:
                return True
    return False


def score_recall(gold: dict, result: dict, invalid: dict | None = None) -> dict:
    """String-level recall. ``invalid`` maps fact id -> reason for gold facts that
    contradict the paper; they leave the denominator and are reported separately."""
    invalid = dict(invalid or {})
    facts = gold.get("facts") or []
    rows = result.get("display_records") or []
    hits = []
    misses = []
    design_summary = []
    invalid_hits = []
    for fact in facts:
        values, kind = fact_values(fact)
        fact_id = fact.get("gold_fact_id") or fact.get("fact_id")
        if fact_id in invalid:
            invalid_hits.append(fact_id)
            continue
        if str(kind).casefold() in DESIGN_SUMMARY_CLASSES:
            design_summary.append(fact_id)
        column = CLASS_COLUMN.get(kind.casefold())
        found = False
        for value in values:
            for row in rows:
                if fact_matches(value, row_cell_text(row, column), kind):
                    found = True
                    break
            if found:
                break
        (hits if found else misses).append(fact_id)
    scored_total = len(facts) - len(design_summary) - len(invalid_hits)
    scored_hits = len([item for item in hits if item not in design_summary])
    return {
        "gold_facts": len(facts),
        "design_summary_facts": design_summary,
        "invalid_gold_facts": {key: invalid[key] for key in invalid_hits},
        "scored_facts": scored_total,
        "matched": scored_hits,
        "recall": round(scored_hits / scored_total, 4) if scored_total else None,
        "recall_including_design_summary": (
            round(len(hits) / len(facts), 4) if facts else None),
        "missed_ids": [item for item in misses if item not in design_summary],
    }


RECALL_JUDGE_PROMPT = """You check whether an extraction result covers the facts a paper reports.

The database stores one row per treatment, and a treatment may target several genes
at once (for example one construct carrying five genes). Count coverage against that
row model, not against one-row-per-gene.

For each fact, decide:
- "covered": some row states it, even when the wording differs, a gene is written
  with or without its full name, or the value sits in a cell, in the outcomes list,
  or in the mixed list. A fact about one gene's readout is covered by a multi-gene
  row when that row's Target Gene includes the gene and the row states that gene's
  result — individually, or as a statement that applies to every gene of the
  treatment (for example "did not differ significantly ... against any of the
  genes").
- "missing": no row states it.

Do not let one claim stand in for a different one:
- a treatment-level outcome of a combined treatment does not cover a fact about a
  gene that the paper reports behaving differently;
- a row saying a gene was reduced does not cover a fact saying it was unchanged.
Judge the value and the gene, not whether the row happens to be single-gene.

Return JSON only: {"decisions": [{"id": "...", "decision": "covered|missing",
"row_index": <number or null>}]}. One decision per fact."""


def judge_recall(gold: dict, result: dict, judge, *, only_missed: list[str] | None = None) -> dict:
    """Ask a model whether the missed facts are covered by the rows in another wording."""
    rows = result.get("display_records") or []
    facts = []
    for fact in gold.get("facts") or []:
        fact_id = fact.get("gold_fact_id") or fact.get("fact_id")
        if only_missed is not None and fact_id not in only_missed:
            continue
        values, kind = fact_values(fact)
        if not values:
            continue
        facts.append({"id": fact_id, "class": kind, "value": values[0][:300]})
    if not facts:
        return {"judged": 0, "covered": 0}
    payload = {
        "rows": [{"index": index, "record": row.get("record") or {},
                  "mixed": row.get("mixed") or ""} for index, row in enumerate(rows)],
        "facts": facts,
    }
    reply = judge(payload)
    decisions = {item.get("id"): item for item in reply.get("decisions", [])
                 if isinstance(item, dict)}
    covered = [key for key, item in decisions.items() if item.get("decision") == "covered"]
    return {"judged": len(facts), "covered": len(covered), "covered_ids": covered}


def score_traceability(result: dict, page_texts: dict[int, str]) -> dict:
    """Recheck every stored position against the page text, independent of stored checks."""
    from services.paper_extraction.validate import PASSING_STATUSES, check_any_position

    records = result.get("records") or []
    checked = ok = 0
    rows_all_ok = 0
    missing_position = 0
    statuses: dict[str, int] = {}
    for row in records:
        fields = row.get("fields") or {}
        positions = row.get("positions") or {}
        outcomes = row.get("outcomes") or []
        covered = {str(item.get("field") or "") for item in outcomes}
        row_ok = bool(fields) or bool(outcomes)
        for name, value in fields.items():
            # Not paper-reported facts: category is a classification, notes is a free
            # annotation, reference is a citation string assembled from the page
            # header (it never appears on the page as one contiguous value).
            if name in {"category", "notes", "reference"} or name in covered:
                continue
            position_text = positions.get(name)
            if not position_text:
                missing_position += 1
                row_ok = False
                continue
            checked += 1
            passed, status = check_any_position(page_texts, value, str(position_text))
            statuses[status] = statuses.get(status, 0) + 1
            if passed and status in PASSING_STATUSES:
                ok += 1
            else:
                row_ok = False
        for outcome in outcomes:
            text = str(outcome.get("text") or "")
            position_text = str(outcome.get("position") or "")
            if not position_text:
                missing_position += 1
                row_ok = False
                continue
            checked += 1
            passed, status = check_any_position(page_texts, text, position_text)
            statuses[status] = statuses.get(status, 0) + 1
            if passed and status in PASSING_STATUSES:
                ok += 1
            else:
                row_ok = False
        if row_ok:
            rows_all_ok += 1
    return {
        "values_checked": checked,
        "values_ok": ok,
        "value_traceability": round(ok / checked, 4) if checked else None,
        "rows": len(records),
        "rows_fully_traced": rows_all_ok,
        "row_traceability": round(rows_all_ok / len(records), 4) if records else None,
        "values_without_position": missing_position,
        "statuses": statuses,
    }


JUDGE_PROMPT = """You check extracted database rows against the paper text they came from.

For each row decide:
- "supported": the paper really reports this treatment and this outcome,
  as the row describes them;
- "unsupported": the row attributes a value or a condition to something the
  paper does not say (wrong gene, wrong dose, invented number, combined
  treatment split into single-gene rows);
- "unclear": the supplied text is not enough to decide.

Judge the row as a whole. Do not reward a row for containing a number that the
paper states somewhere else for a different treatment.

Return JSON only: {"decisions": [{"id": "...", "decision": "supported|unsupported|unclear",
"reason_code": "..."}]}. Return exactly one decision per row."""


def score_correspondence(result: dict, page_texts: dict[int, str], *, judge=None,
                         page_chars: int = 12000) -> dict:
    """Judge each row against the pages it cites.

    Pages are passed nearly in full: a 4000-character excerpt hid sentences near
    the end of long pages and made correct rows look fabricated.
    """
    rows = result.get("display_records") or []
    if judge is None:
        return {"rows": len(rows), "supported": None, "correspondence": None,
                "note": "no judge supplied"}
    cited: set[int] = set()
    entries = []
    for index, row in enumerate(rows):
        # The judge must see every page the row cites: field positions and the
        # positions of its outcomes (a knockdown value often lives on another page).
        cited_positions = list((row.get("positions") or {}).values())
        cited_positions += [outcome.get("position") for outcome in (row.get("outcomes") or [])]
        pages = sorted({int(m.group(1)) for position in cited_positions
                        if (m := re.match(r"^p(\d+)", str(position or "").strip()))})
        cited.update(pages)
        entries.append({
            "id": f"r{index}",
            "row": row.get("record") or {},
            "mixed": row.get("mixed") or "",
            "cited_pages": pages,
        })
    pages_text = {str(page): (page_texts.get(page) or "")[:page_chars] for page in sorted(cited)}
    reply = judge({"pages": pages_text, "rows": entries})
    decisions = {item["id"]: item for item in reply.get("decisions", [])
                 if isinstance(item, dict) and "id" in item}
    supported = sum(1 for item in entries
                    if decisions.get(item["id"], {}).get("decision") == "supported")
    unsupported = [{"id": key, "reason": value.get("reason_code")}
                   for key, value in decisions.items() if value.get("decision") == "unsupported"]
    return {
        "rows": len(rows),
        "supported": supported,
        "unsupported": unsupported,
        "correspondence": round(supported / len(rows), 4) if rows else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score the new extraction path.")
    parser.add_argument("--results", required=True, help="directory with <paper>.json")
    parser.add_argument("--gold", default=str(DEFAULT_GOLD))
    parser.add_argument("--papers", nargs="+", type=int, required=True)
    parser.add_argument("--pdf-dir", default=str(REPO_ROOT / "data" / "fixtures" / "ai_reader"),
                        help="PDFs used by the judge to reach the cited pages")
    parser.add_argument("--out", default="")
    parser.add_argument("--judge", action="store_true",
                        help="run the correspondence judge (needs an API key)")
    parser.add_argument("--judge-recall", action="store_true",
                        help="let a model decide whether missed facts are covered in other words")
    parser.add_argument("--invalid-gold", default=str(REPO_ROOT / "tools" / "paper_evaluation"
                                                      / "invalid_gold_facts.json"),
                        help="gold facts that contradict the paper, keyed by paper index")
    args = parser.parse_args(argv)

    gold_dir = Path(args.gold)
    invalid_path = Path(args.invalid_gold)
    invalid_all = (json.loads(invalid_path.read_text(encoding="utf-8"))
                   if invalid_path.exists() else {})
    totals = {"gold_facts": 0, "scored_facts": 0, "matched": 0, "checked": 0,
              "ok": 0, "rows": 0, "traced": 0}
    report = {"papers": {}, "scores": {}}
    judge = None
    recall_judge = None
    if args.judge or args.judge_recall:
        from runtime_env import load_backend_env

        load_backend_env()
        from services.paper_extraction import model as model_module

        def _ask(system_prompt, payload):
            reply = model_module.call_json([
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ])
            return reply.parsed

        if args.judge:
            judge = lambda payload: _ask(JUDGE_PROMPT, payload)
        if args.judge_recall:
            recall_judge = lambda payload: _ask(RECALL_JUDGE_PROMPT, payload)

    for index in args.papers:
        name = f"{index}.json" if (Path(args.results) / f"{index}.json").exists() else f"paper_{index}.json"
        result_path = Path(args.results) / name
        gold_path = gold_dir / f"paper_{index:02d}.json"
        if not result_path.exists():
            print(f"missing result: {result_path}", file=sys.stderr)
            return 2
        result = json.loads(result_path.read_text(encoding="utf-8"))
        gold = json.loads(gold_path.read_text(encoding="utf-8")) if gold_path.exists() else {"facts": []}

        recall = score_recall(gold, result, invalid_all.get(str(index), {}))
        if args.judge_recall and recall_judge is not None and recall["missed_ids"]:
            verdict = judge_recall(gold, result, recall_judge, only_missed=recall["missed_ids"])
            recall["judge"] = verdict
            recall["matched_judged"] = recall["matched"] + verdict.get("covered", 0)
            recall["recall_judged"] = round(recall["matched_judged"] / recall["gold_facts"], 4)
        page_texts: dict[int, str] = {}
        pdf_path = Path(args.pdf_dir) / f"{index}.pdf"
        if pdf_path.exists():
            from services.paper_extraction.document import load_document

            document = load_document(str(pdf_path), max_pages=None, with_images=False)
            page_texts = {page.number: page.text for page in document.body_pages}
        trace = score_traceability(result, page_texts)
        correspondence = score_correspondence(result, page_texts, judge=judge)

        report["papers"][str(index)] = {"recall": recall, "traceability": trace,
                                        "correspondence": correspondence}
        totals["gold_facts"] += recall["gold_facts"]
        totals["scored_facts"] += recall["scored_facts"]
        totals["matched"] += recall.get("matched_judged", recall["matched"])
        totals["checked"] += trace["values_checked"]
        totals["ok"] += trace["values_ok"]
        totals["rows"] += trace["rows"]
        totals["traced"] += trace["rows_fully_traced"]
        print(f"p{index}: recall {recall['matched']}/{recall['scored_facts']}"
              f"{' (judged ' + str(recall.get('matched_judged')) + ')' if recall.get('matched_judged') else ''}"
              f" [+{len(recall['design_summary_facts'])} design summary] "
              f"| traceability {trace['values_ok']}/{trace['values_checked']} values, "
              f"{trace['rows_fully_traced']}/{trace['rows']} rows "
              f"| correspondence {correspondence.get('correspondence')}")

    report["scores"] = {
        "fact_recall": round(totals["matched"] / totals["scored_facts"], 4)
        if totals["scored_facts"] else None,
        "fact_recall_including_design_summary": (
            round(totals["matched"] / totals["gold_facts"], 4)
            if totals["gold_facts"] else None),
        "value_traceability": round(totals["ok"] / totals["checked"], 4) if totals["checked"] else None,
        "row_traceability": round(totals["traced"] / totals["rows"], 4) if totals["rows"] else None,
    }
    print("\ncombined:", json.dumps(report["scores"], ensure_ascii=False))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("written", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
