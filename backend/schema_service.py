from __future__ import annotations

from typing import Sequence

from config import VALID_TABLES
from database import get_db
from sql_utils import quote_identifier


def _search_column(
    key: str,
    *,
    title: str | None = None,
    width: int = 120,
    ellipsis: bool = True,
    resizable: bool = True,
    filter_type: str | None = None,
    align: str | None = None,
    fixed: str | None = None,
) -> dict:
    column = {
        "key": key,
        "title": title or key,
        "dataIndex": key,
        "width": width,
        "ellipsis": ellipsis,
        "resizable": resizable,
    }
    if filter_type:
        column["filter"] = {"type": filter_type}
    if align:
        column["align"] = align
    if fixed:
        column["fixed"] = fixed
    return column


_SEARCH_COLUMN_TEMPLATES = {
    "sigs": [
        _search_column("ID", width=120),
        _search_column("Target Pest", width=140),
        _search_column("Pest Taxonomy ID", width=120),
        _search_column("Pest Order", width=120, filter_type="multiple"),
        _search_column("Pest Developmental Stage", width=200, filter_type="multiple"),
        _search_column("RNA Type", width=120, filter_type="multiple"),
        _search_column("RNA Production Method", width=200, filter_type="multiple"),
        _search_column("RNA Length", width=140, ellipsis=False),
        _search_column("GC Content", width=100),
        _search_column("RNA Pesticide sequence", width=100),
        _search_column("mRNA Sequence", width=100),
        _search_column("MFE Secondary Structure", width=100),
        _search_column("Centroid Secondary Structure", width=100),
        _search_column("Target Gene", width=120),
        _search_column("Accession", width=120),
        _search_column("Gene Type", width=120, filter_type="multiple"),
        _search_column("Gene Function", width=120),
        _search_column("Experimental Environment", width=200, filter_type="multiple"),
        _search_column("Delivery Material", width=250, filter_type="multiple"),
        _search_column("Feeding Material", width=150),
        _search_column("Dosage", width=120),
        _search_column("Duration", width=120),
        _search_column("Knockdown Efficiency", width=140, filter_type="multiple"),
        _search_column("Relative mRNA Level", width=120),
        _search_column("Phenotype", width=140, filter_type="multiple"),
        _search_column("RNAi Efficiency on Phenotype", width=140, filter_type="multiple"),
        _search_column("Phenotypic Result", width=120),
        _search_column("Reference", width=250),
    ],
    "higs": [
        _search_column("ID", width=120),
        _search_column("Transgenic Plant", width=140),
        _search_column("Plant Taxonomy ID", width=120),
        _search_column("Transgenic  Site", width=120, filter_type="multiple"),
        _search_column("Transformation Method", width=120, filter_type="multiple"),
        _search_column("Expression System", width=100, filter_type="multiple"),
        _search_column("Vector", width=100),
        _search_column("Target Pest", width=140),
        _search_column("Pest Taxonomy ID", width=120),
        _search_column("Pest Order", width=100, filter_type="multiple"),
        _search_column("Pest Developmental Stage", width=100, filter_type="multiple"),
        _search_column("RNA Type", width=100, filter_type="multiple"),
        _search_column("RNA Length", width=100),
        _search_column("GC Content", width=100),
        _search_column("RNA Pesticide sequence", width=100),
        _search_column("mRNA Sequence", width=100),
        _search_column("MFE Secondary Structure", width=100),
        _search_column("Centroid Secondary Structure", width=100),
        _search_column("Target Gene", width=120),
        _search_column("Accession", width=120),
        _search_column("Gene Type", width=100, filter_type="multiple"),
        _search_column("Gene Function", width=120),
        _search_column("Experimental Environment", width=100, filter_type="multiple"),
        _search_column("Duration", width=120),
        _search_column("Phenotype", width=120, filter_type="multiple"),
        _search_column("RNAi Efficiency on Phenotype", width=120, filter_type="multiple"),
        _search_column("Phenotypic Result", width=120),
        _search_column("Knockdown Efficiency", width=120, filter_type="multiple"),
        _search_column("Relative mRNA Level", width=120),
        _search_column("Notes", width=120),
        _search_column("Reference", width=250),
    ],
    "migs": [
        _search_column("ID", width=120),
        _search_column("Microbe", width=150),
        _search_column("Microbe Taxonomy ID", width=120),
        _search_column("Microbe Category", width=100, filter_type="multiple"),
        _search_column("Vector", width=100),
        _search_column("Yield", width=100),
        _search_column("Target Pest", width=140),
        _search_column("Pest Taxonomy ID", width=120),
        _search_column("Pest Order", width=150, filter_type="multiple"),
        _search_column("Pest Developmental Stage", width=100, filter_type="multiple"),
        _search_column("RNA Type", width=100, filter_type="multiple"),
        _search_column("RNA Production Method", width=100, filter_type="multiple"),
        _search_column("RNA Length", width=100),
        _search_column("GC Content", width=100),
        _search_column("RNA Pesticide sequence", width=100),
        _search_column("mRNA Sequence", width=100),
        _search_column("MFE Secondary Structure", width=100),
        _search_column("Centroid Secondary Structure", width=100),
        _search_column("Target Gene", width=120),
        _search_column("Accession", width=120),
        _search_column("Gene Type", width=140, filter_type="multiple"),
        _search_column("Gene Function", width=120),
        _search_column("Experimental Environment", width=100, filter_type="multiple"),
        _search_column("Application Method", width=100, filter_type="multiple"),
        _search_column("Feeding Material", width=150),
        _search_column("Dosage", width=120),
        _search_column("Duration", width=120),
        _search_column("Knockdown Efficiency", width=120, filter_type="multiple"),
        _search_column("Relative mRNA Level", width=120),
        _search_column("Phenotype", width=120, filter_type="multiple"),
        _search_column("RNAi Efficiency on Phenotype", width=120, filter_type="multiple"),
        _search_column("Phenotypic Result", width=120),
        _search_column("Notes", width=120),
        _search_column("Time Post-Application", width=120),
        _search_column("Reference", width=250),
    ],
    "vigs": [
        _search_column("ID", width=120),
        _search_column("Virus", width=120),
        _search_column("Virus Taxonomy ID", width=120),
        _search_column("Vector", width=120),
        _search_column("Target Pest", width=140),
        _search_column("Pest Taxonomy ID", width=120),
        _search_column("Pest Order", width=120, filter_type="multiple"),
        _search_column("Pest Developmental Stage", width=150, filter_type="multiple"),
        _search_column("RNA Type", width=120, filter_type="multiple"),
        _search_column("RNA Length", width=100),
        _search_column("GC Content", width=100),
        _search_column("RNA Pesticide sequence", width=100),
        _search_column("Target mRNA Sequence", width=150),
        _search_column("MFE Secondary Structure", width=100),
        _search_column("Centroid Secondary Structure", width=100),
        _search_column("Target Gene", width=120),
        _search_column("GenBank/Accession", width=120),
        _search_column("Gene Type", width=150, filter_type="multiple"),
        _search_column("Gene Function", width=120),
        _search_column("Experimental Environment", width=120, filter_type="multiple"),
        _search_column("Application Method", width=120, filter_type="multiple"),
        _search_column("Feeding Material", width=150),
        _search_column("Duration", width=120),
        _search_column("Knockdown Efficiency", width=120, filter_type="multiple"),
        _search_column("Relative mRNA Level", width=120),
        _search_column("Phenotype", width=120, filter_type="multiple"),
        _search_column("RNAi Efficiency on Phenotype", width=120, filter_type="multiple"),
        _search_column("Phenotypic Result", width=120),
        _search_column("Notes", width=120),
        _search_column("Time Post-Application", width=120),
        _search_column("Reference", width=250),
    ],
    "others": [
        _search_column("ID", width=120),
        _search_column("Target Pest", width=140),
        _search_column("Pest Taxonomy ID", width=120),
        _search_column("Pest Order", width=120, filter_type="multiple"),
        _search_column("Pest Developmental Stage", width=200, filter_type="multiple"),
        _search_column("RNA Type", width=120, filter_type="multiple"),
        _search_column("RNA Production Method", width=200, filter_type="multiple"),
        _search_column("RNA Length", width=140),
        _search_column("GC Content", width=100),
        _search_column("RNA Pesticide sequence", width=100),
        _search_column("mRNA Sequence", width=100),
        _search_column("MFE Secondary Structure", width=100),
        _search_column("Centroid Secondary Structure", width=100),
        _search_column("Target Gene", width=120),
        _search_column("Accession", width=120),
        _search_column("Gene Type", width=120, filter_type="multiple"),
        _search_column("Gene Function", width=120),
        _search_column("Experimental Environment", width=200, filter_type="multiple"),
        _search_column("Application Method", width=120, filter_type="multiple"),
        _search_column("Delivery Material", width=120, filter_type="multiple"),
        _search_column("Feeding Material", width=150),
        _search_column("Dosage", width=120),
        _search_column("Duration", width=120),
        _search_column("Knockdown Efficiency", width=120, filter_type="multiple"),
        _search_column("Relative mRNA Level", width=120),
        _search_column("Phenotype", width=120, filter_type="multiple"),
        _search_column("RNAi Efficiency on Phenotype", width=120, filter_type="multiple"),
        _search_column("Phenotypic Result", width=120),
        _search_column("Notes", width=120),
        _search_column("Reference", width=250),
    ],
}

_SEARCH_DEFAULT_SELECTED_COLUMNS = {
    "sigs": [
        "Target Pest",
        "Pest Order",
        "Target Gene",
        "Gene Type",
        "Knockdown Efficiency",
        "Phenotype",
        "RNAi Efficiency on Phenotype",
    ],
    "higs": [
        "Transgenic Plant",
        "Target Pest",
        "Pest Order",
        "Target Gene",
        "Gene Type",
        "Knockdown Efficiency",
        "Phenotype",
        "RNAi Efficiency on Phenotype",
    ],
    "migs": [
        "Microbe",
        "Target Pest",
        "Pest Order",
        "Target Gene",
        "Gene Type",
        "Knockdown Efficiency",
        "Phenotype",
        "RNAi Efficiency on Phenotype",
    ],
    "vigs": [
        "Virus",
        "Target Pest",
        "Pest Order",
        "Target Gene",
        "Gene Type",
        "Knockdown Efficiency",
        "Phenotype",
        "RNAi Efficiency on Phenotype",
    ],
    "others": [
        "Target Pest",
        "Pest Order",
        "Target Gene",
        "Gene Type",
        "Knockdown Efficiency",
        "Phenotype",
        "RNAi Efficiency on Phenotype",
    ],
}

_DETAIL_SECTION_TEMPLATES = {
    "sigs": [
        {
            "title": "Target Pest",
            "fields": [
                {"key": "ID", "label": "ID"},
                {"key": "Target Pest", "label": "Target Pest"},
                {"key": "Pest Taxonomy ID", "label": "Pest Taxonomy ID"},
                {"key": "Pest Order", "label": "Pest Order"},
                {"key": "Pest Developmental Stage", "label": "Pest Developmental Stage"},
            ],
        },
        {
            "title": "RNA Pesticide",
            "fields": [
                {"key": "RNA Length", "label": "RNA Length"},
                {"key": "RNA Pesticide sequence", "label": "RNA Pesticide sequence"},
                {"key": "mRNA Sequence", "label": "mRNA Sequence"},
                {"key": "GC Content", "label": "GC Content"},
                {"key": "RNA Type", "label": "RNA Type"},
                {"key": "RNA Production Method", "label": "RNA Production Method"},
            ],
        },
        {
            "title": "Target Gene",
            "fields": [
                {"key": "Target Gene", "label": "Target Gene"},
                {"key": "Gene Type", "label": "Gene Type"},
                {"key": "Gene Function", "label": "Gene Function"},
                {"key": "Accession", "label": "Accession"},
            ],
        },
        {
            "title": "RNA prediction",
            "fields": [
                {"key": "Secondary Structure", "label": "Secondary Structure", "virtual": True},
                {"key": "Structure Image", "label": "Structure Image", "virtual": True},
            ],
        },
        {
            "title": "Experimental Conditions",
            "fields": [
                {"key": "Delivery Material", "label": "Delivery Material"},
                {"key": "Feeding Material", "label": "Feeding Material"},
                {"key": "Experimental Environment", "label": "Experimental Environment"},
                {"key": "Dosage", "label": "Dosage"},
                {"key": "Duration", "label": "Duration"},
            ],
        },
        {
            "title": "RNAi Effect",
            "fields": [
                {"key": "Phenotype", "label": "Phenotype"},
                {"key": "RNAi Efficiency on Phenotype", "label": "RNAi Efficiency on Phenotype"},
                {"key": "Phenotypic Result", "label": "Phenotypic Result"},
                {"key": "Knockdown Efficiency", "label": "Knockdown Efficiency"},
                {"key": "Relative mRNA Level", "label": "Relative mRNA Level"},
            ],
        },
        {
            "title": "Other",
            "fields": [
                {"key": "Notes", "label": "Notes"},
                {"key": "Reference", "label": "Reference"},
            ],
        },
    ],
    "higs": [
        {
            "title": "Transgenic Plant",
            "fields": [
                {"key": "ID", "label": "ID"},
                {"key": "Transgenic Plant", "label": "Transgenic Plant"},
                {"key": "Plant Taxonomy ID", "label": "Plant Taxonomy ID"},
                {"key": "Transgenic  Site", "label": "Transgenic  Site"},
                {"key": "Transformation Method", "label": "Transformation Method"},
                {"key": "Expression System", "label": "Expression System"},
            ],
        },
        {
            "title": "Target Pest",
            "fields": [
                {"key": "Vector", "label": "Vector"},
                {"key": "Target Pest", "label": "Target Pest"},
                {"key": "Pest Taxonomy ID", "label": "Pest Taxonomy ID"},
                {"key": "Pest Order", "label": "Pest Order"},
                {"key": "Pest Developmental Stage", "label": "Pest Developmental Stage"},
            ],
        },
        {
            "title": "RNA Pesticide",
            "fields": [
                {"key": "RNA Length", "label": "RNA Length"},
                {"key": "RNA Pesticide sequence", "label": "RNA Pesticide sequence"},
                {"key": "mRNA Sequence", "label": "mRNA Sequence"},
                {"key": "GC Content", "label": "GC Content"},
                {"key": "RNA Type", "label": "RNA Type"},
                {"key": "RNA Production Method", "label": "RNA Production Method"},
            ],
        },
        {
            "title": "Target Gene",
            "fields": [
                {"key": "Target Gene", "label": "Target Gene"},
                {"key": "Gene Type", "label": "Gene Type"},
                {"key": "Gene Function", "label": "Gene Function"},
                {"key": "Accession", "label": "Accession"},
            ],
        },
        {
            "title": "RNA prediction",
            "fields": [
                {"key": "Secondary Structure", "label": "Secondary Structure", "virtual": True},
                {"key": "Structure Image", "label": "Structure Image", "virtual": True},
            ],
        },
        {
            "title": "RNAi Effect",
            "fields": [
                {"key": "Experimental Environment", "label": "Experimental Environment"},
                {"key": "Duration", "label": "Duration"},
                {"key": "Phenotype", "label": "Phenotype"},
                {"key": "RNAi Efficiency on Phenotype", "label": "RNAi Efficiency on Phenotype"},
                {"key": "Phenotypic Result", "label": "Phenotypic Result"},
                {"key": "Knockdown Efficiency", "label": "Knockdown Efficiency"},
                {"key": "Relative mRNA Level", "label": "Relative mRNA Level"},
            ],
        },
        {
            "title": "Other",
            "fields": [
                {"key": "Notes", "label": "Notes"},
                {"key": "Reference", "label": "Reference"},
            ],
        },
    ],
    "migs": [
        {
            "title": "Microbe Information",
            "fields": [
                {"key": "ID", "label": "ID"},
                {"key": "Microbe", "label": "Microbe Name"},
                {"key": "Microbe Category", "label": "Microbe Category"},
                {"key": "Vector", "label": "Vector"},
                {"key": "Yield", "label": "Yield"},
            ],
        },
        {
            "title": "Target Pest",
            "fields": [
                {"key": "Target Pest", "label": "Target Pest"},
                {"key": "Pest Taxonomy ID", "label": "Pest Taxonomy ID"},
                {"key": "Pest Order", "label": "Pest Order"},
                {"key": "Pest Developmental Stage", "label": "Pest Developmental Stage"},
            ],
        },
        {
            "title": "RNA Pesticide",
            "fields": [
                {"key": "RNA Type", "label": "RNA Type"},
                {"key": "RNA Production Method", "label": "RNA Production Method"},
                {"key": "RNA Length", "label": "RNA Length"},
                {"key": "GC Content", "label": "GC Content"},
                {"key": "RNA Pesticide sequence", "label": "RNA Pesticide sequence"},
                {"key": "mRNA Sequence", "label": "mRNA Sequence"},
            ],
        },
        {
            "title": "Target Gene",
            "fields": [
                {"key": "Target Gene", "label": "Target Gene"},
                {"key": "Gene Type", "label": "Gene Type"},
                {"key": "Gene Function", "label": "Gene Function"},
                {"key": "Accession", "label": "Accession"},
            ],
        },
        {
            "title": "RNA prediction",
            "fields": [
                {"key": "Secondary Structure", "label": "Secondary Structure", "virtual": True},
                {"key": "Structure Image", "label": "Structure Image", "virtual": True},
            ],
        },
        {
            "title": "Experimental Conditions",
            "fields": [
                {"key": "Experimental Environment", "label": "Experimental Environment"},
                {"key": "Application Method", "label": "Application Method"},
                {"key": "Feeding Material", "label": "Feeding Material"},
                {"key": "Dosage", "label": "Dosage"},
                {"key": "Duration", "label": "Duration"},
            ],
        },
        {
            "title": "RNAi Effect",
            "fields": [
                {"key": "Knockdown Efficiency", "label": "Knockdown Efficiency"},
                {"key": "Relative mRNA Level", "label": "Relative mRNA Level"},
                {"key": "Phenotype", "label": "Phenotype"},
                {"key": "RNAi Efficiency on Phenotype", "label": "RNAi Efficiency on Phenotype"},
                {"key": "Phenotypic Result", "label": "Phenotypic Result"},
            ],
        },
        {
            "title": "Other",
            "fields": [
                {"key": "Notes", "label": "Notes"},
                {"key": "Reference", "label": "Reference"},
            ],
        },
    ],
    "vigs": [
        {
            "title": "Virus Information",
            "fields": [
                {"key": "ID", "label": "ID"},
                {"key": "Virus", "label": "Virus"},
                {"key": "Vector", "label": "Vector"},
            ],
        },
        {
            "title": "Target Pest",
            "fields": [
                {"key": "Target Pest", "label": "Target Pest"},
                {"key": "Pest Taxonomy ID", "label": "Pest Taxonomy ID"},
                {"key": "Pest Order", "label": "Pest Order"},
                {"key": "Pest Developmental Stage", "label": "Pest Developmental Stage"},
            ],
        },
        {
            "title": "RNA Pesticide",
            "fields": [
                {"key": "RNA Length", "label": "RNA Length"},
                {"key": "RNA Pesticide sequence", "label": "RNA Pesticide sequence"},
                {"key": "mRNA Sequence", "label": "mRNA Sequence"},
                {"key": "GC Content", "label": "GC Content"},
                {"key": "RNA Type", "label": "RNA Type"},
                {"key": "RNA Production Method", "label": "RNA Production Method"},
            ],
        },
        {
            "title": "Target Gene",
            "fields": [
                {"key": "Target Gene", "label": "Target Gene"},
                {"key": "Gene Type", "label": "Gene Type"},
                {"key": "Gene Function", "label": "Gene Function"},
                {"key": "Accession", "label": "Accession"},
            ],
        },
        {
            "title": "RNA prediction",
            "fields": [
                {"key": "Secondary Structure", "label": "Secondary Structure", "virtual": True},
                {"key": "Structure Image", "label": "Structure Image", "virtual": True},
            ],
        },
        {
            "title": "Experimental Conditions",
            "fields": [
                {"key": "Application Method", "label": "Application Method"},
                {"key": "Feeding Material", "label": "Feeding Material"},
                {"key": "Experimental Environment", "label": "Experimental Environment"},
                {"key": "Duration", "label": "Duration"},
            ],
        },
        {
            "title": "RNAi Effect",
            "fields": [
                {"key": "Phenotype", "label": "Phenotype"},
                {"key": "RNAi Efficiency on Phenotype", "label": "RNAi Efficiency on Phenotype"},
                {"key": "Phenotypic Result", "label": "Phenotypic Result"},
                {"key": "Knockdown Efficiency", "label": "Knockdown Efficiency"},
                {"key": "Relative mRNA Level", "label": "Relative mRNA Level"},
            ],
        },
        {
            "title": "Other",
            "fields": [
                {"key": "Notes", "label": "Notes"},
                {"key": "Reference", "label": "Reference"},
            ],
        },
    ],
    "others": [
        {
            "title": "Target Pest",
            "fields": [
                {"key": "ID", "label": "ID"},
                {"key": "Target Pest", "label": "Target Pest"},
                {"key": "Pest Taxonomy ID", "label": "Pest Taxonomy ID"},
                {"key": "Pest Order", "label": "Pest Order"},
                {"key": "Pest Developmental Stage", "label": "Pest Developmental Stage"},
            ],
        },
        {
            "title": "RNA Pesticide",
            "fields": [
                {"key": "RNA Length", "label": "RNA Length"},
                {"key": "RNA Pesticide sequence", "label": "RNA Pesticide sequence"},
                {"key": "mRNA Sequence", "label": "mRNA Sequence"},
                {"key": "GC Content", "label": "GC Content"},
                {"key": "RNA Type", "label": "RNA Type"},
                {"key": "RNA Production Method", "label": "RNA Production Method"},
            ],
        },
        {
            "title": "Target Gene",
            "fields": [
                {"key": "Target Gene", "label": "Target Gene"},
                {"key": "Gene Type", "label": "Gene Type"},
                {"key": "Gene Function", "label": "Gene Function"},
                {"key": "Accession", "label": "Accession"},
            ],
        },
        {
            "title": "RNA prediction",
            "fields": [
                {"key": "Secondary Structure", "label": "Secondary Structure", "virtual": True},
                {"key": "Structure Image", "label": "Structure Image", "virtual": True},
            ],
        },
        {
            "title": "Experimental Conditions",
            "fields": [
                {"key": "Application Method", "label": "Application Method"},
                {"key": "Delivery Material", "label": "Delivery Material"},
                {"key": "Feeding Material", "label": "Feeding Material"},
                {"key": "Experimental Environment", "label": "Experimental Environment"},
                {"key": "Dosage", "label": "Dosage"},
                {"key": "Duration", "label": "Duration"},
            ],
        },
        {
            "title": "RNAi Effect",
            "fields": [
                {"key": "Phenotype", "label": "Phenotype"},
                {"key": "RNAi Efficiency on Phenotype", "label": "RNAi Efficiency on Phenotype"},
                {"key": "Phenotypic Result", "label": "Phenotypic Result"},
                {"key": "Knockdown Efficiency", "label": "Knockdown Efficiency"},
                {"key": "Relative mRNA Level", "label": "Relative mRNA Level"},
            ],
        },
        {
            "title": "Other",
            "fields": [
                {"key": "Notes", "label": "Notes"},
                {"key": "Reference", "label": "Reference"},
            ],
        },
    ],
}


def _all_table_columns(conn) -> dict[str, list[str]]:
    """Column names for every data table in one round trip.

    The per-table PRAGMA shim costs one catalog query each; the search path
    needs all five at once, so it is cheaper to ask for them together.
    """
    names = sorted(VALID_TABLES)
    rows = conn.execute(
        """
        SELECT table_name, column_name
        FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = ANY(%s)
        ORDER BY table_name, ordinal_position
        """,
        (names,),
    ).fetchall()
    schema = {name: [] for name in names}
    for row in rows:
        schema.setdefault(row["table_name"], []).append(row["column_name"])
    return schema


def get_table_columns(conn=None, table: str | None = None):
    owns_conn = False
    if conn is None:
        conn = get_db()
        owns_conn = True

    try:
        if table:
            rows = conn.execute(f"PRAGMA table_info({quote_identifier(table)})").fetchall()
            return [row["name"] for row in rows]

        return _all_table_columns(conn)
    finally:
        if owns_conn:
            conn.close()


def build_detail_sections(table: str, columns: Sequence[str]) -> list[dict]:
    templates = _DETAIL_SECTION_TEMPLATES.get(table, [])
    column_set = set(columns)
    sections = []

    for section in templates:
        fields = []
        for field in section.get("fields", []):
            key = field["key"]
            if field.get("virtual") or key in column_set:
                fields.append({k: v for k, v in field.items() if k != "virtual"})
        if fields:
            sections.append({"title": section["title"], "fields": fields})

    return sections


def build_search_columns(table: str, columns: Sequence[str]) -> list[dict]:
    templates = _SEARCH_COLUMN_TEMPLATES.get(table, [])
    column_set = set(columns)
    search_columns = []

    for column in templates:
        key = column["key"]
        if key in column_set:
            search_columns.append(dict(column))

    if not search_columns:
        search_columns = [
            {
                "key": key,
                "title": key,
                "dataIndex": key,
                "width": 120,
                "ellipsis": True,
                "resizable": True,
            }
            for key in columns
            if key != "row_id"
        ]

    return search_columns


def build_default_selected_columns(table: str, columns: Sequence[str]) -> list[str]:
    defaults = _SEARCH_DEFAULT_SELECTED_COLUMNS.get(table, [])
    column_set = set(columns)
    selected = [key for key in defaults if key in column_set]
    if selected:
        return selected
    return [key for key in columns if key != "row_id"]


def build_search_page_schema(table: str, columns: Sequence[str]) -> dict:
    return {
        "search_columns": build_search_columns(table, columns),
        "default_selected_columns": build_default_selected_columns(table, columns),
    }
