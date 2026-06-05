from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from database import get_db

from ._common import normalize_text, tokenize, unique_sorted, _word_boundary_in, _word_boundary_in, _word_boundary_in, _word_boundary_in, _word_boundary_in


_ROOT = Path(__file__).resolve().parents[2]
_MAPPING_PATH = _ROOT / "outer_reference" / "RAGdictionary" / "pest_name_mapping.md"
_NCBI_CACHE_PATH = Path(__file__).resolve().parents[2] / "backend_operator" / "ncbi_cache.json"


_ORDER_ALIASES = {
    "Lepidoptera": ["鳞翅目", "lepidoptera"],
    "Hemiptera": ["半翅目", "hemiptera"],
    "Coleoptera": ["鞘翅目", "coleoptera"],
    "Diptera": ["双翅目", "diptera"],
    "Thysanoptera": ["缨翅目", "thysanoptera"],
    "Orthoptera": ["直翅目", "orthoptera"],
    "Hymenoptera": ["膜翅目", "hymenoptera"],
    "Blattodea": ["蜚蠊目", "blattodea"],
    "Lepidopteran": ["鳞翅目"],
}

_COMMON_SPECIES_ALIASES = {
    "Bemisia tabaci": ["whitefly", "silverleaf whitefly", "烟粉虱", "白粉虱"],
    "Helicoverpa armigera": ["cotton bollworm", "棉铃虫"],
    "Plutella xylostella": ["diamondback moth", "小菜蛾"],
    "Ostrinia furnacalis": ["asian corn borer", "亚洲玉米螟"],
    "Ostrinia nubilalis": ["european corn borer", "玉米螟"],
    "Spodoptera exigua": ["beet armyworm", "甜菜夜蛾"],
    "Spodoptera litura": ["oriental armyworm", "斜纹夜蛾"],
    "Nilaparvata lugens": ["brown planthopper", "褐飞虱"],
}

_LITERAL_SPECIES_RE = re.compile(r"\b([A-Z][a-z]{2,}\s+[a-z][a-z-]{2,})\b")
_NON_SPECIES_LITERAL_STARTS = {
    # existing
    "can",
    "show",
    "how",
    "what",
    "which",
    "open",
    "pull",
    "high",
    "rnai",
    "why",
    "explain",
    "tell",
    "describe",
    "discuss",
    "compare",
    # operation verbs (prevent false species matches)
    "list",
    "find",
    "count",
    "get",
    "give",
    "fetch",
    "search",
    "retrieve",
    "display",
    "browse",
    "select",
    "return",
    "check",
    "look",
    "bring",
    "take",
    "make",
    "help",
    "need",
    "want",
    "accession",
    "application",
    "category",
    "delivery",
    "gene",
    "material",
    "method",
    "microbe",
    "pest",
    "plant",
    "rank",
    "record",
    "records",
    "sequence",
    "table",
    "tables",
    "target",
    "transgenic",
    "values",
    "vector",
}

_NON_SPECIES_LITERAL_SECONDS = {
    "across",
    "and",
    "by",
    "count",
    "different",
    "for",
    "from",
    "in",
    "is",
    "list",
    "lookup",
    "method",
    "not",
    "of",
    "or",
    "order",
    "present",
    "rank",
    "reported",
    "show",
    "present",
    "record",
    "records",
    "result",
    "results",
    "sequence",
    "site",
    "target",
    "table",
    "tables",
    "to",
    "value",
    "values",
    "versus",
    "vs",
    "with",
}


@dataclass
class EntityRecord:
    canonical_name: str
    entity_type: str = "species"
    aliases: list[str] = field(default_factory=list)
    taxonomy_id: str | None = None
    source: str = "mapping"

    def all_terms(self) -> list[str]:
        return unique_sorted([self.canonical_name, *self.aliases])


def _extract_mapping_rows(path: Path) -> list[tuple[str, str]]:
    if not path.exists():
        return []
    rows = []
    for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line.startswith("|"):
            continue
        if "---" in line:
            continue
        parts = [part.strip() for part in line.strip("|").split("|")]
        if len(parts) < 2:
            continue
        left, right = parts[0], parts[1]
        if not left or not right:
            continue
        if "中文" in left or "Target Pest" in right:
            continue
        rows.append((left, right))
    return rows


def _load_ncbi_cache(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if isinstance(data, dict):
        return data
    return {}


def _is_valid_literal_species(value: str) -> bool:
    text = str(value or "").strip()
    if not _LITERAL_SPECIES_RE.fullmatch(text):
        return False
    parts = text.split()
    if len(parts) != 2:
        return False
    first, second = parts[0].lower(), parts[1].lower()
    return first not in _NON_SPECIES_LITERAL_STARTS and second not in _NON_SPECIES_LITERAL_SECONDS


class EntityIndex:
    def __init__(self):
        self.records: list[EntityRecord] = []
        self._build()

    def _add_record(self, record: EntityRecord):
        existing = next((item for item in self.records if item.canonical_name == record.canonical_name and item.entity_type == record.entity_type), None)
        if existing:
            existing.aliases = unique_sorted([*existing.aliases, *record.aliases])
            if not existing.taxonomy_id:
                existing.taxonomy_id = record.taxonomy_id
            existing.source = existing.source or record.source
            return
        self.records.append(record)

    def _build(self):
        for chinese_name, scientific_name in _extract_mapping_rows(_MAPPING_PATH):
            self._add_record(
                EntityRecord(
                    canonical_name=scientific_name,
                    entity_type="species",
                    aliases=[chinese_name, scientific_name],
                    source="pest_name_mapping",
                )
            )

        for canonical_name, aliases in _COMMON_SPECIES_ALIASES.items():
            self._add_record(
                EntityRecord(
                    canonical_name=canonical_name,
                    entity_type="species",
                    aliases=[canonical_name, *aliases],
                    source="common_aliases",
                )
            )

        for canonical_name, payload in _load_ncbi_cache(_NCBI_CACHE_PATH).items():
            if not isinstance(canonical_name, str):
                continue
            taxonomy_id = None
            aliases = [canonical_name]
            if isinstance(payload, dict):
                taxonomy_id = str(payload.get("tax_id") or payload.get("taxonomy_id") or "") or None
                for key in ("aliases", "synonyms", "common_names"):
                    values = payload.get(key)
                    if isinstance(values, list):
                        aliases.extend([str(item) for item in values if item])
            self._add_record(
                EntityRecord(
                    canonical_name=canonical_name,
                    entity_type="species",
                    aliases=aliases,
                    taxonomy_id=taxonomy_id,
                    source="ncbi_cache",
                )
            )

        self._load_runtime_normalization()

    def _load_runtime_normalization(self):
        if os.environ.get("ENTITY_INDEX_REFRESH_FROM_DB", "").strip().lower() not in {"1", "true", "yes"}:
            return
        conn = None
        try:
            conn = get_db()
            table_exists = conn.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'entity_normalization_latest'
                ) AS exists
                """
            ).fetchone()
            if not table_exists or not table_exists["exists"]:
                return

            rows = conn.execute(
                """
                SELECT entity_type, original_text, scientific_name, resolved_name,
                       match_method, confidence, hit_count
                FROM entity_normalization_latest
                ORDER BY hit_count DESC, updated_at DESC
                LIMIT 500
                """
            ).fetchall()
        except Exception:
            return
        finally:
            try:
                if conn is not None:
                    conn.close()
            except Exception:
                pass

        for row in rows:
            entity_type = str(row["entity_type"] or "species")
            canonical_name = str(row["scientific_name"] or row["resolved_name"] or row["original_text"] or "").strip()
            if not canonical_name:
                continue
            aliases = [canonical_name]
            for key in ("original_text", "resolved_name", "scientific_name"):
                value = str(row[key] or "").strip()
                if value:
                    aliases.append(value)
            self._add_record(
                EntityRecord(
                    canonical_name=canonical_name,
                    entity_type=entity_type,
                    aliases=aliases,
                    source="entity_normalization_latest",
                )
            )

    @staticmethod
    def _score(query_norm: str, record: EntityRecord) -> tuple[float, str | None]:
        best_score = 0.0
        best_alias = None
        query_tokens = set(tokenize(query_norm))
        for alias in record.all_terms():
            alias_norm = normalize_text(alias)
            if not alias_norm:
                continue
            if alias_norm == query_norm:
                return 1.0, alias
            if _word_boundary_in(alias_norm, query_norm):
                score = 0.92 + min(len(alias_norm), len(query_norm)) / max(len(alias_norm), len(query_norm)) * 0.06
                if score > best_score:
                    best_score = score
                    best_alias = alias
                continue
            alias_tokens = set(tokenize(alias_norm))
            if not alias_tokens:
                continue
            jaccard = len(query_tokens & alias_tokens) / len(query_tokens | alias_tokens) if query_tokens | alias_tokens else 0.0
            ratio = SequenceMatcher(None, query_norm, alias_norm).ratio()
            score = max(jaccard * 0.7 + ratio * 0.3, ratio * 0.85)
            if score > best_score:
                best_score = score
                best_alias = alias
        return best_score, best_alias

    def search(self, query: str, top_k: int = 8, entity_type: str | None = None) -> list[dict]:
        query_norm = normalize_text(query)
        if not query_norm:
            return []

        scored = []
        for record in self.records:
            if entity_type and record.entity_type != entity_type:
                continue
            score, matched_alias = self._score(query_norm, record)
            if score <= 0.45:
                continue
            scored.append(
                {
                    "entity_type": record.entity_type,
                    "canonical_name": record.canonical_name,
                    "aliases": list(record.aliases),
                    "taxonomy_id": record.taxonomy_id,
                    "source": record.source,
                    "score": round(min(score, 1.0), 4),
                    "matched_alias": matched_alias,
                }
            )

        scored.sort(key=lambda item: (-item["score"], item["canonical_name"]))
        return scored[:top_k]

    def extract_hints(self, query: str) -> dict:
        lowered = normalize_text(query)
        entity_candidates = self.search(query, top_k=8)
        species_candidates = [item for item in entity_candidates if item["entity_type"] == "species"]
        seen_species = {normalize_text(item["canonical_name"]) for item in species_candidates}
        for match in _LITERAL_SPECIES_RE.findall(query or ""):
            canonical = str(match).strip()
            canonical_norm = normalize_text(canonical)
            if not canonical or canonical_norm in seen_species or not _is_valid_literal_species(canonical):
                continue
            species_candidates.append(
                {
                    "entity_type": "species",
                    "canonical_name": canonical,
                    "aliases": [canonical],
                    "taxonomy_id": None,
                    "source": "literal_query",
                    "score": 0.97,
                    "matched_alias": canonical,
                }
            )
            seen_species.add(canonical_norm)
        species_candidates.sort(key=lambda item: (-float(item.get("score", 0.0)), item.get("canonical_name", "")))
        order_candidates = []
        for canonical, aliases in _ORDER_ALIASES.items():
            terms = unique_sorted([canonical, *aliases])
            for term in terms:
                term_norm = normalize_text(term)
                if term_norm and (term_norm == lowered or term_norm in lowered):
                    order_candidates.append(
                        {
                            "entity_type": "pest_order",
                            "canonical_name": canonical,
                            "aliases": terms,
                            "score": 0.98 if term_norm == lowered else 0.88,
                            "matched_alias": term,
                            "source": "order_alias",
                        }
                    )
                    break

        return {
            "entity_candidates": entity_candidates,
            "species_candidates": species_candidates,
            "order_candidates": order_candidates,
            "resolved_entities": [item for item in entity_candidates if item["score"] >= 0.85],
        }

    def resolve(self, query: str, entity_type: str | None = None) -> dict | None:
        candidates = self.search(query, top_k=1, entity_type=entity_type)
        return candidates[0] if candidates else None
