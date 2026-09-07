"""AI Reader entry/evidence pipeline public API."""

from .contract import (
    CURATION_POLICY_VERSION,
    PIPELINE_VERSION,
    SCHEMA_VERSION,
    ContractResult,
    build_contract,
)

__all__ = [
    "CURATION_POLICY_VERSION",
    "PIPELINE_VERSION",
    "SCHEMA_VERSION",
    "ContractResult",
    "build_contract",
]
