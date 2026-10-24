"""Conservative canonical identities: names alone never establish equivalence."""
from __future__ import annotations

import hashlib
import re
from copy import deepcopy
from urllib.parse import quote

from .schema import stable_id


def _component(value):
    return quote(str(value).strip(), safe="._-")


class CanonicalResolver:
    """Explicit verified gene mappings, keyed by taxon and normalized alias.

    Records contain namespace, canonical_id, taxon_scope (taxon node ID),
    label, aliases and status='verified'. Ambiguous aliases remain unresolved.
    This deliberately does not trust the legacy name-only normalization cache.
    """
    def __init__(self, gene_resolutions=()):
        self.records = deepcopy(list(gene_resolutions))
        self.genes = {}
        for record in self.records:
            if record.get("status") != "verified":
                continue
            if not all(record.get(k) for k in ("namespace", "canonical_id", "taxon_scope")):
                raise ValueError("Canonical gene mapping requires namespace, ID and taxon scope")
            if not str(record["taxon_scope"]).startswith("taxon:"):
                raise ValueError("Canonical gene requires resolved taxon")
            node_id = "gene:{}:{}:{}".format(_component(record["namespace"]), _component(record["canonical_id"]), record["taxon_scope"])
            payload = {k: record[k] for k in ("namespace", "canonical_id", "taxon_scope")}
            for alias in [record.get("label", ""), *(record.get("aliases") or [])]:
                key = (record["taxon_scope"], str(alias).strip().casefold())
                if key[1]:
                    self.genes.setdefault(key, {})[node_id] = payload

    def taxon(self, taxonomy_id, label, *, local_scope):
        taxid = str(taxonomy_id or "").strip()
        if re.fullmatch(r"[1-9][0-9]*", taxid):
            return f"taxon:ncbi_taxonomy:{taxid}", "taxon", dict(namespace="ncbi_taxonomy", canonical_id=taxid)
        payload = dict(label=str(label or ""), reported_taxonomy_id=taxid, local_scope=local_scope,
                       resolution_status="unresolved")
        return stable_id("unresolved_taxon", payload), "unresolved_taxon", payload

    def gene(self, label, *, taxon_scope, local_scope):
        matches = self.genes.get((taxon_scope, str(label).strip().casefold()), {})
        if len(matches) == 1:
            node_id, payload = next(iter(matches.items()))
            return node_id, "gene", payload
        payload = dict(label=str(label), taxon_scope=taxon_scope, local_scope=local_scope,
                       resolution_status="ambiguous" if matches else "unresolved")
        return stable_id("unresolved_gene", payload), "unresolved_gene", payload


def canonical_sequence(value):
    normalized = re.sub(r"[\s-]+", "", str(value or "")).upper().replace("U", "T")
    if not normalized or not re.fullmatch("[ACGT]+", normalized):
        return None
    return "rna:" + hashlib.sha256(normalized.encode("ascii")).hexdigest(), dict(
        normalized_sequence=normalized, normalization="uppercase; remove spaces/hyphens; U-to-T")
