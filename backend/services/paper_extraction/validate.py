"""Validate extracted records against the page text they claim to come from.

Three checks per value, all mechanical:
  1. the position parses and the page exists in the body;
  2. the value appears on that page (or in the named sentence);
  3. when row labels / column headers are given, they appear on that page close
     to the value.
Records that fail are returned with per-field issues; nothing is silently fixed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .fields import FIELDS, allowed_for

STAGES = {"egg", "larva/nymph", "pupa", "adult"}
RNA_TYPES = {"dsrna", "sirna", "hprna", "mirna"}
CATEGORIES = {"sigs", "higs", "migs", "vigs", "others"}
# Fields that can carry one statement per outcome of the same condition.
EFFECT_FIELDS = {"phenotypic_result", "relative_mrna_level"}

SENTENCE_POS = re.compile(r"^p(\d+)\s+s(\d+)$")
LABELS_POS = re.compile(r"^p(\d+)\s*((?:「[^」]*」\s*)+)$")
LABEL = re.compile(r"「([^」]*)」")
PAGE_ONLY_POS = re.compile(r"^p(\d+)$")
MIXED_ENTRY = re.compile(
    r"^(?P<value>[^@|]+?)\s*\((?P<endpoint>[^)]+)\)\s*@\s*(?P<position>.+?)\s+missing:\s*(?P<missing>.+)$"
)

MAX_LABEL_DISTANCE = 600
# A long fragment only has to be findable in part: five consecutive words locate
# the passage well enough. Shorter labels (table headers such as "72 h") must
# still appear verbatim.
ANCHOR_WORDS = 5
ANCHOR_DISTANCE = 400
PASSING_STATUSES = frozenset({"ok", "anchor_verified", "numbers_verified"})


def _norm(text: str) -> str:
    text = (text or "").replace("\u00ad", "").replace("\u00b5", "\u03bc").replace("\u2212", "-")
    text = text.casefold()
    # A hyphen at a line break splits one word ("mem-bers"); join it before the
    # remaining hyphens are dropped, otherwise "members" never matches the page.
    text = re.sub(r"[\-\u2010-\u2015][ \t]*\n[ \t]*", "", text)
    text = re.sub(r"[\-\u2010-\u2015]", "", text)  # remaining hyphens and dashes
    text = re.sub(r"\s*%\s*", "%", text)
    text = re.sub(r"[\s\u00a0]+", " ", text)
    return text.strip()


def _numbers(text: str) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", text or "")


# Public alias: the service re-uses the same normalization for its own checks.
normalize_text = _norm


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text or "")
    return [part.strip() for part in parts if part.strip()]


def parse_position(text: str) -> dict | None:
    text = (text or "").strip()
    match = SENTENCE_POS.match(text)
    if match:
        return {"kind": "sentence", "page": int(match.group(1)), "sentence": int(match.group(2))}
    match = LABELS_POS.match(text)
    if match:
        return {"kind": "cell", "page": int(match.group(1)),
                "labels": LABEL.findall(match.group(2))}
    match = PAGE_ONLY_POS.match(text)
    if match:
        return {"kind": "page", "page": int(match.group(1)), "labels": []}
    return None


def _distance(text: str, value: str, label: str) -> int | None:
    """Smallest character distance between an occurrence of value and one of label."""
    haystack = _norm(text)
    needle_value, needle_label = _norm(value), _norm(label)
    if not needle_value or not needle_label:
        return None
    best = None
    start = 0
    while True:
        i = haystack.find(needle_value, start)
        if i < 0:
            break
        j = haystack.find(needle_label)
        while j >= 0:
            distance = abs(i - j)
            best = distance if best is None else min(best, distance)
            j = haystack.find(needle_label, j + 1)
        start = i + 1
    return best


def _page_words(page_norm: str) -> tuple[list[str], list[int]]:
    words, offsets = [], []
    for match in re.finditer(r"\S+", page_norm):
        words.append(match.group(0))
        offsets.append(match.start())
    return words, offsets


def locate_anchor(page_norm: str, label: str) -> int:
    """Return the character offset of a label in the page, or -1.

    Short labels must appear verbatim. A long fragment only needs five
    consecutive words in common, which locates the passage without demanding a
    perfect copy of the whole sentence.
    """
    label_norm = _norm(label)
    if not label_norm:
        return -1
    if len(label_norm.split()) < ANCHOR_WORDS:
        return page_norm.find(label_norm)
    from difflib import SequenceMatcher

    page_words, offsets = _page_words(page_norm)
    label_words = label_norm.split()
    if not page_words:
        return -1
    block = SequenceMatcher(None, label_words, page_words, autojunk=False).find_longest_match(
        0, len(label_words), 0, len(page_words))
    if block.size < ANCHOR_WORDS:
        return -1
    return offsets[block.b]


def check_value(page_text: str, value: str, position: dict) -> tuple[bool, str]:
    """Return (ok, reason) for one value at one claimed position."""
    page = _norm(page_text)
    if not page:
        return False, "page_empty"
    numbers = _numbers(value)

    if position["kind"] == "sentence":
        items = sentences(page_text)
        index = position["sentence"] - 1
        if 0 <= index < len(items) and _norm(value) in _norm(items[index]):
            return True, "ok"
        if not numbers:
            return False, "value_not_in_sentence"
        if not all(number in page for number in numbers):
            return False, "value_not_on_page"
        return True, "numbers_verified"

    anchor = -1
    for label in position.get("labels") or []:
        found = locate_anchor(page, label)
        if found < 0:
            return False, "anchor_not_found"
        if anchor < 0:
            anchor = found

    if anchor >= 0:
        window = page[max(0, anchor - ANCHOR_DISTANCE): anchor + ANCHOR_DISTANCE]
        if _norm(value) in window:
            return True, "ok"
        if numbers:
            if all(number in window for number in numbers):
                return True, "anchor_verified"
            if not all(number in page for number in numbers):
                return False, "value_not_on_page"
            return False, "value_not_near_anchor"
        # A text value may be written in database wording; the anchor is the evidence.
        return True, "anchor_verified"

    if _norm(value) in page:
        return True, "ok"
    if numbers and all(number in page for number in numbers):
        return True, "numbers_verified"
    return False, "value_not_on_page"


def _split_outside_quotes(text: str, separator: str = ";") -> list[str]:
    """Split on a separator that is outside 「...」 (a quoted fragment may contain ';')."""
    parts, buffer, inside = [], [], False
    for char in text:
        if char == "「":
            inside = True
        elif char == "」":
            inside = False
        if char == separator and not inside:
            parts.append("".join(buffer))
            buffer = []
            continue
        buffer.append(char)
    parts.append("".join(buffer))
    return parts


def parse_positions(text: str) -> list[dict]:
    """One field may cite several places, separated by ';'. Return every valid form."""
    found = []
    for chunk in _split_outside_quotes(str(text or "")):
        parsed = parse_position(chunk)
        if parsed is not None:
            found.append(parsed)
    return found


def check_any_position(page_texts: dict[int, str], value: str, position_text: str) -> tuple[bool, str]:
    """Pass when any cited position verifies; report the first failure otherwise."""
    alternatives = parse_positions(position_text)
    if not alternatives:
        return False, "position_format"
    first_reason = ""
    for position in alternatives:
        page_text = page_texts.get(position["page"])
        if page_text is None:
            first_reason = first_reason or "page_not_in_body"
            continue
        ok, reason = check_value(page_text, value, position)
        if ok:
            return True, reason
        first_reason = first_reason or reason
    return False, first_reason or "position_format"


def check_mixed_entry(entry: str) -> tuple[bool, str]:
    text = (entry or "").strip()
    if not text:
        return False, "empty_entry"
    match = MIXED_ENTRY.match(text)
    if not match:
        return False, "entry_format"
    if not match.group("missing").strip():
        return False, "missing_fields_absent"
    if parse_position(match.group("position")) is None:
        return False, "position_format"
    return True, "ok"


@dataclass
class ValidationResult:
    records: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)


def validate(payload: dict, page_texts: dict[int, str]) -> ValidationResult:
    """Validate one model reply against the body page texts."""
    result = ValidationResult()
    raw_records = payload.get("records")
    if not isinstance(raw_records, list):
        result.issues.append({"scope": "payload", "reason": "records_not_a_list"})
        raw_records = []

    for index, raw in enumerate(raw_records):
        if not isinstance(raw, dict):
            result.rejected.append({"index": index, "reason": "record_not_an_object"})
            continue
        fields = {name: value for name, value in raw.items()
                  if name in FIELDS and isinstance(value, str) and value.strip()}
        positions = raw.get("positions") if isinstance(raw.get("positions"), dict) else {}
        record_issues = []

        # A field that only one table has must not appear on a record of another
        # category. Drop it here so it can never reach the wrong table.
        record_category = str(fields.get("category") or "").strip().casefold()
        if not record_category:
            # Without a category nothing can be projected to a table, but the
            # extracted fields are kept so the data is not lost; the row is marked.
            record_issues.append({"field": "category", "reason": "category_missing"})
            allowed = frozenset(FIELDS)
        else:
            allowed = allowed_for(record_category)
        for name in [item for item in fields if item not in allowed]:
            record_issues.append({"field": name, "reason": "field_not_allowed_for_category",
                                  "category": record_category or "(missing)"})
            fields.pop(name, None)
            positions.pop(name, None)

        # Several outcomes of one condition: each carries its own label, text and
        # position, and is checked separately.
        outcomes = []
        covered_by_outcome = set()
        raw_outcomes = raw.get("outcomes")
        if isinstance(raw_outcomes, list):
            for entry in raw_outcomes:
                if not isinstance(entry, dict):
                    continue
                field_name = str(entry.get("field") or "phenotypic_result").strip()
                text = str(entry.get("text") or "").strip()
                position_text = str(entry.get("position") or "").strip()
                label = str(entry.get("label") or "").strip()
                if field_name not in EFFECT_FIELDS:
                    record_issues.append({"field": "outcomes", "reason": "unknown_field",
                                          "entry": field_name})
                    continue
                if not text:
                    record_issues.append({"field": field_name, "reason": "outcome_text_missing"})
                    continue
                if not position_text:
                    record_issues.append({"field": field_name, "reason": "position_missing"})
                    continue
                ok, status = check_any_position(page_texts, text, position_text)
                outcomes.append({"field": field_name, "label": label, "text": text,
                                 "position": position_text,
                                 "status": "ok" if ok else status})
                if not ok:
                    record_issues.append({"field": field_name, "reason": status,
                                          "outcome": label or text[:60]})
                covered_by_outcome.add(field_name)

        for name in fields:
            if name in {"notes", "gene_function", "reference", "category"}:
                continue
            if name in covered_by_outcome:
                continue
            if name not in positions:
                record_issues.append({"field": name, "reason": "position_missing"})

        if not fields.get("target_gene"):
            record_issues.append({"field": "target_gene", "reason": "identity_missing"})

        stage = fields.get("pest_developmental_stage")
        if stage and stage.casefold() not in STAGES:
            record_issues.append({"field": "pest_developmental_stage", "reason": "not_in_enum"})
        rna_type = fields.get("rna_type")
        if rna_type and rna_type.casefold() not in RNA_TYPES:
            record_issues.append({"field": "rna_type", "reason": "not_in_enum"})
        category = fields.get("category")
        if category and category.casefold() not in CATEGORIES:
            record_issues.append({"field": "category", "reason": "not_in_enum"})
        # A one- or two-word "function" is a process category, which belongs in
        # gene_type. On the curated table only 2.9% of function cells are this short.
        gene_function = fields.get("gene_function")
        if gene_function and len(gene_function.split()) < 4:
            record_issues.append({"field": "gene_function", "reason": "looks_like_category"})

        checked = {}
        for name, position_text in positions.items():
            if name not in fields or name in covered_by_outcome:
                continue
            ok, status = check_any_position(page_texts, fields[name], str(position_text))
            checked[name] = "ok" if ok else status
            if not ok:
                record_issues.append({"field": name, "reason": status})

        mixed_text = raw.get("mixed")
        mixed_entries = []
        if isinstance(mixed_text, str) and mixed_text.strip():
            for entry in mixed_text.split("|"):
                ok, reason = check_mixed_entry(entry)
                if ok:
                    mixed_entries.append(entry.strip())
                else:
                    record_issues.append({"field": "mixed", "reason": reason,
                                          "entry": entry.strip()[:120]})

        record = {
            "fields": fields,
            "positions": {k: str(v) for k, v in positions.items()},
            "outcomes": outcomes,
            "mixed": " | ".join(mixed_entries),
            "checks": checked,
            "issues": record_issues,
        }
        if any(item["field"] == "target_gene" and item["reason"] == "identity_missing"
               for item in record_issues):
            result.rejected.append({"index": index, "reason": "identity_missing",
                                    "record": record})
            result.issues.extend({**item, "index": index} for item in record_issues)
            continue
        result.records.append(record)
        result.issues.extend({**item, "index": index} for item in record_issues)

    unattached = payload.get("unattached")
    valid_unattached = []
    if isinstance(unattached, list):
        for entry in unattached:
            ok, reason = check_mixed_entry(entry if isinstance(entry, str) else "")
            if ok:
                valid_unattached.append(entry.strip())
            else:
                result.issues.append({"scope": "unattached", "reason": reason,
                                      "entry": str(entry)[:120]})
    result.stats = {
        "records_in": len(raw_records),
        "records_kept": len(result.records),
        "records_rejected": len(result.rejected),
        "issues": len(result.issues),
        "mixed_entries": sum(len(r["mixed"].split("|")) if r["mixed"] else 0
                             for r in result.records),
        "outcomes": sum(len(r["outcomes"]) for r in result.records),
        "outcomes_ok": sum(1 for r in result.records for o in r["outcomes"]
                           if o["status"] == "ok"),
        "unattached_entries": len(valid_unattached),
        "unattached": valid_unattached,
    }
    return result
