from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from ._common import cosine_similarity, jaccard_score, load_json, normalize_text, stable_hash_vector, tokenize, unique_sorted


_ROOT = Path(__file__).resolve().parents[2]
_PATTERN_PATH = _ROOT / "outer_reference" / "query_pattern_vector_eval_results.json"
_CACHE_PATH = Path(__file__).resolve().with_name("query_pattern_embeddings.cache.json")


def _collect_patterns(node, out: dict[str, dict]):
    if isinstance(node, dict):
        nested_pattern = node.get("pattern")
        if isinstance(nested_pattern, dict):
            _collect_patterns(nested_pattern, out)
            for key, value in node.items():
                if key != "pattern":
                    _collect_patterns(value, out)
            return
        if node.get("type") == "query_pattern" and node.get("id"):
            out.setdefault(node["id"], node)
        for value in node.values():
            _collect_patterns(value, out)
    elif isinstance(node, list):
        for item in node:
            _collect_patterns(item, out)


def _pattern_text(pattern: dict) -> str:
    parts = [pattern.get("id", "")]
    parts.extend(pattern.get("user_examples") or [])
    parts.extend(slot.get("name", "") for slot in pattern.get("slots") or [])
    parts.append(json.dumps(pattern.get("plan_template") or {}, ensure_ascii=False))
    return "\n".join(part for part in parts if part)


@dataclass
class PatternRecord:
    id: str
    type: str = "query_pattern"
    user_examples: list[str] = field(default_factory=list)
    slots: list[dict] = field(default_factory=list)
    plan_template: dict = field(default_factory=dict)

    def search_text(self) -> str:
        return _pattern_text(
            {
                "id": self.id,
                "user_examples": self.user_examples,
                "slots": self.slots,
                "plan_template": self.plan_template,
            }
        )


class QueryPatternIndex:
    def __init__(self, pattern_path: Path | None = None, cache_path: Path | None = None):
        self.pattern_path = pattern_path or _PATTERN_PATH
        self.cache_path = cache_path or _CACHE_PATH
        self.records: list[PatternRecord] = []
        self._record_lookup: dict[str, PatternRecord] = {}
        self._embeddings: dict[str, list[float]] = {}
        self._query_embedding_cache: dict[str, list[float]] = {}
        self._encoder = None
        self._embedding_dim = int(os.environ.get("QUERY_PATTERN_EMBEDDING_DIM", "384"))
        self._vector_backend = self._preferred_backend()
        self._build()

    def _build(self):
        raw = load_json(self.pattern_path, default={})
        extracted: dict[str, dict] = {}
        _collect_patterns(raw, extracted)
        for pattern_id, pattern in extracted.items():
            record = PatternRecord(
                id=pattern_id,
                type=str(pattern.get("type") or "query_pattern"),
                user_examples=[str(item) for item in pattern.get("user_examples") or [] if item],
                slots=[dict(slot) for slot in pattern.get("slots") or [] if isinstance(slot, dict)],
                plan_template=dict(pattern.get("plan_template") or {}),
            )
            if not record.user_examples and not record.plan_template:
                continue
            self.records.append(record)
            self._record_lookup[record.id] = record

        self.records.sort(key=lambda item: item.id)
        self._load_cache()
        self._ensure_embeddings()

    def _load_cache(self):
        cache = load_json(self.cache_path, default={})
        if not isinstance(cache, dict):
            return
        model_name = cache.get("model_name")
        vector_backend = cache.get("vector_backend")
        if model_name and model_name != self._encoder_name():
            return
        if vector_backend and vector_backend != self._vector_backend:
            return
        if not vector_backend:
            return
        embeddings = cache.get("embeddings")
        if isinstance(embeddings, dict):
            for pattern_id, vector in embeddings.items():
                if isinstance(vector, list) and vector:
                    self._embeddings[pattern_id] = [float(item) for item in vector]

    def _save_cache(self):
        try:
            payload = {
                "model_name": self._encoder_name(),
                "dim": self._embedding_dim,
                "vector_backend": self._vector_backend,
                "embeddings": self._embeddings,
            }
            self.cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _encoder_name(self) -> str:
        return os.environ.get("QUERY_PATTERN_EMBEDDING_MODEL", "outer_reference/model/bge-small-zh-v1.5")

    def _preferred_backend(self) -> str:
        model_name = self._encoder_name()
        model_path = Path(model_name)
        if not model_path.is_absolute():
            model_path = _ROOT / model_name
        return "sentence_transformers" if model_path.exists() else "hash"

    def _load_encoder(self):
        if self._encoder is not None:
            return self._encoder
        model_name = self._encoder_name()
        try:
            from sentence_transformers import SentenceTransformer

            model_path = Path(model_name)
            if not model_path.is_absolute():
                model_path = _ROOT / model_name
            if not model_path.exists():
                self._encoder = False
                self._vector_backend = "hash"
                return None
            self._encoder = SentenceTransformer(str(model_path))
            if self._vector_backend != "sentence_transformers":
                self._vector_backend = "sentence_transformers"
                self._embeddings = {}
                self._query_embedding_cache = {}
            return self._encoder
        except Exception:
            self._encoder = False
            self._vector_backend = "hash"
            return None

    def _encode(self, text: str) -> list[float]:
        normalized = normalize_text(text)
        if not normalized:
            return [0.0] * self._embedding_dim

        encoder = self._load_encoder()
        if encoder:
            try:
                vector = encoder.encode([text], normalize_embeddings=True)[0]
                return [float(item) for item in vector]
            except Exception:
                self._encoder = False
                self._vector_backend = "hash"

        return stable_hash_vector(text, dim=self._embedding_dim)

    def _pattern_embedding(self, record: PatternRecord) -> list[float]:
        if record.id in self._embeddings:
            return self._embeddings[record.id]
        pieces = record.user_examples or []
        if not pieces:
            pieces = [record.search_text()]
        vectors = [self._encode(piece) for piece in pieces if piece]
        if not vectors:
            vector = [0.0] * self._embedding_dim
        else:
            vector = [sum(values) / len(vectors) for values in zip(*vectors)]
        self._embeddings[record.id] = vector
        return vector

    def _ensure_embeddings(self):
        missing = False
        for record in self.records:
            if record.id not in self._embeddings:
                missing = True
                self._embeddings[record.id] = self._pattern_embedding(record)
        if missing:
            self._save_cache()

    def _keyword_score(self, query: str, record: PatternRecord) -> float:
        query_tokens = set(tokenize(query))
        if not query_tokens:
            return 0.0
        pattern_tokens = set(tokenize(record.search_text()))
        if not pattern_tokens:
            return 0.0
        score = jaccard_score(query_tokens, pattern_tokens)
        query_norm = normalize_text(query)
        search_text = normalize_text(record.search_text())

        if any(term in query_norm for term in ("高效", "高效率", "high efficiency", "high-efficiency", "high knockdown")):
            if "high" in search_text or "efficiency" in search_text or "high_efficiency" in record.id:
                score += 0.12

        if any(term in query_norm for term in ("靶基因", "target gene", "target genes")):
            if "target gene" in search_text or "target_gene" in record.id or "target_genes" in record.id:
                score += 0.10

        if any(term in query_norm for term in ("whitefly", "白粉虱", "烟粉虱", "bemisia tabaci")):
            if any(slot.get("maps_to") == "Target Pest" for slot in record.slots):
                score += 0.08

        return min(score, 1.0)

    def search(self, query: str, top_k: int = 5, intent: str | None = None) -> list[dict]:
        query_norm = normalize_text(query)
        if not query_norm:
            return []

        query_vector = self._query_embedding_cache.get(query_norm)
        if query_vector is None:
            query_vector = self._encode(query)
            self._query_embedding_cache[query_norm] = query_vector

        scored = []
        for record in self.records:
            vector = self._pattern_embedding(record)
            cosine = cosine_similarity(query_vector, vector)
            keyword = self._keyword_score(query, record)
            score = min((cosine * 0.6) + (keyword * 0.4), 1.0)

            if intent == "navigate":
                route_bias = 0.02 if record.plan_template.get("output_mode") == "table" else 0.0
                score += route_bias

            scored.append(
                {
                    "id": record.id,
                    "type": record.type,
                    "score": round(min(score, 1.0), 4),
                    "pattern": {
                        "id": record.id,
                        "type": record.type,
                        "user_examples": list(record.user_examples),
                        "slots": [dict(slot) for slot in record.slots],
                        "plan_template": dict(record.plan_template),
                    },
                }
            )

        scored.sort(key=lambda item: (-item["score"], item["id"]))
        return scored[:top_k]

    def best_match(self, query: str, intent: str | None = None) -> dict | None:
        matches = self.search(query, top_k=1, intent=intent)
        return matches[0] if matches else None
