"""Audit AI index false positives and tokenization behavior.

This script is a consolidated replacement for one-off root-level debug/audit
scripts. It is read-only and prints suspicious short aliases and query matches
from the gene, entity, and value indexes.
"""

from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.ai_indexes._common import normalize_text, tokenize  # noqa: E402
from services.ai_indexes.entity_index import EntityIndex  # noqa: E402
from services.ai_indexes.gene_index import GeneIndex  # noqa: E402
from services.ai_indexes.value_index import ValueIndex  # noqa: E402


COMMON_WORDS_3 = [
    "can", "the", "and", "for", "are", "but", "not", "you", "all", "had",
    "her", "was", "one", "our", "out", "day", "get", "has", "him", "his",
    "how", "its", "may", "new", "now", "old", "see", "way", "who", "did",
    "got", "let", "say", "she", "too", "use", "big", "few", "run", "set",
    "try", "ask", "men", "own", "put", "end", "top", "red", "eye", "sit",
]

COMMON_WORDS_4_PLUS = [
    "data", "gene", "list", "show", "find", "give", "tell", "help", "want",
    "need", "look", "make", "take", "come", "what", "when", "with", "from",
    "this", "that", "they", "been", "have", "will", "more", "some", "than",
    "them", "very", "just", "like", "long", "much", "such", "each", "pull",
    "about", "after", "again", "being", "below", "could", "every", "first",
    "found", "great", "house", "large", "learn", "never", "other", "place",
    "plant", "point", "right", "small", "sound", "spell", "still", "study",
    "their", "there", "these", "thing", "think", "three", "water", "where",
    "which", "world", "would", "write", "query", "search", "result", "table",
    "record", "column", "filter", "value", "number", "count", "total",
]

TEST_QUERIES = [
    "Can you pull up the SIGS data for Spodoptera exigua?",
    "Show me the target genes for Spodoptera exigua",
    "What genes are in the SIGS table?",
    "List all records for Spodoptera exigua",
    "Find genes with high knockdown efficiency",
    "How many genes are in the database?",
    "Give me the data for CaN gene",
    "Tell me about Spodoptera exigua",
    "I want to see the gene list",
    "Please show me the results",
    "What is the knockdown efficiency?",
    "Show me dsRNA data",
    "List all high efficiency records",
]


def _print_header(title: str) -> None:
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def audit_gene_index() -> None:
    _print_header("AUDIT 1: GeneIndex")
    gene_index = GeneIndex()
    gene_map: dict[str, list[str]] = {}
    for record in gene_index.records:
        norm = normalize_text(record.canonical_name)
        if norm:
            gene_map.setdefault(norm, []).append(record.canonical_name)

    print(f"Total normalized genes: {len(gene_map)}")
    print("\nGenes that are common 3-letter English words:")
    for word in COMMON_WORDS_3:
        if word in gene_map:
            print(f"  {word!r} -> {gene_map[word]}")

    print("\nGenes that are common 4+ letter English words:")
    for word in COMMON_WORDS_4_PLUS:
        if word in gene_map:
            print(f"  {word!r} -> {gene_map[word]}")

    print("\nGenes matching inside common words:")
    for norm, originals in sorted(gene_map.items()):
        if len(norm) < 3:
            continue
        for word in [*COMMON_WORDS_3, *COMMON_WORDS_4_PLUS]:
            if norm in word and norm != word:
                print(f"  gene {norm!r} ({originals[0]}) is substring of {word!r}")
                break

    print("\nGene matches for common queries:")
    for query in TEST_QUERIES:
        matches = [
            (item["canonical_name"], item["score"], item["matched_alias"])
            for item in gene_index.search(query, top_k=3)
            if item["score"] >= 0.7
        ]
        if matches:
            print(f"  Query: {query!r}")
            for name, score, alias in matches:
                print(f"    -> {name!r} (score: {score}, alias: {alias!r})")


def audit_entity_index() -> None:
    _print_header("AUDIT 2: EntityIndex")
    entity_index = EntityIndex()
    print(f"Total entity records: {len(entity_index.records)}")

    print("\nSpecies aliases with normalized length <= 4:")
    for record in entity_index.records:
        for alias in record.all_terms():
            norm = normalize_text(alias)
            if 2 <= len(norm) <= 4:
                print(f"  {alias!r} (norm: {norm!r}) -> {record.canonical_name}")

    print("\nEntity matches for common queries:")
    for query in TEST_QUERIES:
        matches = [
            (item["canonical_name"], item["score"], item["matched_alias"], item["entity_type"])
            for item in entity_index.search(query, top_k=2)
            if item["score"] >= 0.6
        ]
        if matches:
            print(f"  Query: {query!r}")
            for name, score, alias, entity_type in matches:
                print(f"    -> {name!r} (score: {score}, alias: {alias!r}, type: {entity_type})")


def audit_value_index() -> None:
    _print_header("AUDIT 3: ValueIndex")
    value_index = ValueIndex()
    print(f"Total value records: {len(value_index.records)}")

    print("\nValue aliases with normalized length <= 3:")
    for record in value_index.records:
        for alias in record.all_terms():
            norm = normalize_text(alias)
            if 1 <= len(norm) <= 3:
                print(f"  {alias!r} (norm: {norm!r}) -> column={record.column}, value={record.canonical_value}")

    print("\nValue matches for common queries:")
    for query in TEST_QUERIES:
        matches = [
            (item["canonical_value"], item["score"], item["matched_alias"], item["column"])
            for item in value_index.search(query, top_k=2)
            if item["score"] >= 0.6
        ]
        if matches:
            print(f"  Query: {query!r}")
            for value, score, alias, column in matches:
                print(f"    -> {value!r} (score: {score}, alias: {alias!r}, column: {column})")


def audit_tokenization() -> None:
    _print_header("AUDIT 4: Tokenization")
    for query in TEST_QUERIES[:8]:
        print(f"Query: {query!r}")
        print(f"  normalized: {normalize_text(query)!r}")
        print(f"  tokens: {tokenize(query)}")


def main() -> None:
    audit_gene_index()
    audit_entity_index()
    audit_value_index()
    audit_tokenization()


if __name__ == "__main__":
    main()
