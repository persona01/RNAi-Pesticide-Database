from __future__ import annotations

from functools import lru_cache

from .entity_index import EntityIndex
from .gene_index import GeneIndex


@lru_cache(maxsize=1)
def get_shared_entity_index() -> EntityIndex:
    return EntityIndex()


@lru_cache(maxsize=1)
def get_shared_gene_index() -> GeneIndex:
    return GeneIndex()
