from __future__ import annotations

from functools import lru_cache

from .entity_index import EntityIndex
from .gene_index import GeneIndex
from .query_pattern_index import QueryPatternIndex
from .schema_index import SchemaIndex
from .value_index import ValueIndex


@lru_cache(maxsize=1)
def get_shared_schema_index() -> SchemaIndex:
    return SchemaIndex()


@lru_cache(maxsize=1)
def get_shared_entity_index() -> EntityIndex:
    return EntityIndex()


@lru_cache(maxsize=1)
def get_shared_value_index() -> ValueIndex:
    return ValueIndex(schema_index=get_shared_schema_index())


@lru_cache(maxsize=1)
def get_shared_query_pattern_index() -> QueryPatternIndex:
    return QueryPatternIndex()


@lru_cache(maxsize=1)
def get_shared_gene_index() -> GeneIndex:
    return GeneIndex()
