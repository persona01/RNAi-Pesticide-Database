"""Compact prompts for the AI Reader extraction workflow."""
from __future__ import annotations
from typing import Any, Iterable

PROMPT_VERSION = "ai-reader-prompt"
VALID_CATEGORIES = ("sigs", "higs", "migs", "vigs", "others")
DERIVED_FIELD_KEYS = {
    "pest_taxonomy_id", "plant_taxonomy_id", "microbe_taxonomy_id", "virus_taxonomy_id",
    "mrna_sequence", "mfe_secondary_structure", "centroid_secondary_structure", "gc_content",
}
UNFROZEN_EFFICIENCY_FIELD_KEYS = {
    "knockdown_efficiency",
    "rnai_efficiency_on_phenotype",
}
SUSPENDED_FIELD_KEYS = UNFROZEN_EFFICIENCY_FIELD_KEYS | {"gene_type"}
MODEL_EXCLUDED_FIELD_KEYS = DERIVED_FIELD_KEYS | SUSPENDED_FIELD_KEYS

def normalize_categories(values: Iterable[Any] | None) -> list[str]:
    result: list[str] = []
    for value in values or []:
        category = str(value or "").strip().lower()
        if category in VALID_CATEGORIES and category not in result:
            result.append(category)
    return result

def build_core_policy() -> str:
    return f"""AI Reader policy ({PROMPT_VERSION}).
Extract database rows from the supplied RNAi paper text. Use only information reported by this paper, use concise English source wording, return null when a database value is absent, and never invent or import facts from cited studies.
Do not extract Acknowledgements/Acknowledgments, References, Bibliography, Literature Cited, or facts that appear only in citations. If a supplied page contains both article content and one of those sections, use only the article content before that section heading.
Return only experiments eligible for the RNAi pesticide database: an intended target RNAi treatment, an independent target treatment, or an eligible optimization of a target RNAi treatment. A target treatment remains eligible when it reports no significant effect, no mortality, or ineffective silencing.
Exclude negative-control, positive control, reference control, water-only or water control, vehicle control, untreated control, carrier-only control, non-target-gene control, comparator or baseline-only treatment, safety or biosafety experiment, and non-target organism experiment; do not return them as database records. Determine role from the experiment's purpose, not merely from whether RNA was administered or an effect was observed. A treated target experiment may report a comparison with a control: mentioning that comparison does not make the treated target record a control record.
One record must describe one coherent treatment and result unit. Keep different formulations, delivery or feeding materials, doses, developmental stages, RNA sequences or lengths, target genes, and independently tested treatments in separate records. These records are evidence variants: dose, delivery, formulation, or duration does not change entry identity. Never borrow a value from another record to fill a blank.
Consolidate duplicate descriptions only when every shared populated identity and treatment value agrees and the paper explicitly links them to the same treatment. A missing versus populated treatment-boundary value is not sufficient for consolidation. Preserve separate partial records when linkage is uncertain.
Target Pest, Target Gene, and RNA Type in a record must belong to the same treatment. Preserve the exact gene symbol and subtype suffix. A co-silenced gene is target information, not Delivery Material. RNA production primers may populate an allowed production field; qRT-PCR primers may not.
Entry identity is the normalized target-gene set plus the reported RNA sequence itself. Different target-gene combinations are different entries, including every distinct double-gene or triple-gene combination. Punctuation such as plus signs, semicolons, commas, or “and” may separate members of the same target-gene set; punctuation alone must not create a new entry. When the RNA sequence is not reported, leave it null and do not infer that two records use the same sequence.
Every record may include owner_binding with exactly target_genes, measured_genes, and source_quote. target_genes is an array containing the complete gene combination that owns the treatment and its reported outcomes. measured_genes is an array of genes directly measured by a molecular result and may be empty. When member genes have separate molecular values, return one evidence record per measured gene, repeat the same complete target_genes combination, and put only that record's measured gene in measured_genes; never compress several member-gene values into one unlabeled value. source_quote is a short supporting quote when confidently available; use null otherwise. Missing source_quote does not invalidate an otherwise supported record. Never assign a single-gene result or another treatment's result to a double-gene or triple-gene owner.
Category is selected separately for every record from final pest exposure. Direct injection, immersion, external feeding, spray, petiole uptake, and purified RNA are sigs; RNA-expressing plant tissue is higs; live microbial delivery is migs; infectious viral delivery is vigs. Production context alone must not determine category.
Do not put injection, spray, feeding, or uptake wording in Delivery Material. Delivery Material is the RNA carrier or formulation; bare dsRNA is not a carrier.
Return exactly one JSON object with exactly this response envelope: {{"status":"success","records":[...],"reason":null}}. If and only if the supplied pages contain no supported database rows, return {{"status":"no_evidence","records":[],"reason":"short explanation"}}. Never return a top-level array, a single record object, or a differently named record collection.
Each record must contain category, owner_binding, plus only the allowed database field keys listed below. Do not add any other record keys."""

def _field_lines(fields: dict[str, Any], excluded: set[str] | None = None) -> list[str]:
    lines: list[str] = []
    excluded = excluded or set()
    for key, meta in fields.items():
        validation = (meta or {}).get("ai_reader_validation") or {}
        if (
            key in MODEL_EXCLUDED_FIELD_KEYS
            or key in excluded
            or validation.get("mode") == "suspended"
        ):
            continue
        line = f"- {key}: {str((meta or {}).get('db_column') or key)}"
        enums = [
            str(value).strip()
            for value in ((meta or {}).get("enums") or [])
            if str(value).strip()
        ]
        if enums:
            line += " (allowed values: " + ", ".join(enums) + ")"
        aliases = validation.get("aliases") or validation.get("value_aliases")
        if isinstance(aliases, dict) and aliases:
            line += "; accepted source aliases: " + ", ".join(
                f"{source} -> {target}" for source, target in aliases.items()
            )
        lines.append(line)
    return lines

def build_extraction_prompt(registry: dict[str, Any], categories: Iterable[Any] | None) -> str:
    normalized = normalize_categories(categories) or ["others"]
    base_fields = registry.get("base_fields", {})
    base_keys = set(base_fields)
    field_sections = [
        "Fields allowed for every category:",
        *(_field_lines(base_fields) or ["- (none)"]),
    ]
    for category in normalized:
        category_fields = registry.get("specific_fields", {}).get(category, {})
        field_sections.extend(
            [
                f"Fields allowed only when category={category}:",
                *(_field_lines(category_fields, base_keys) or ["- (none)"]),
            ]
        )
    return (
        build_core_policy()
        + "\nAllowed category values for this request: " + ", ".join(normalized)
        + ". Assign the correct category separately to each record.\n"
        + "\n".join(field_sections)
        + "\nA record may use only category, owner_binding, the fields allowed for every category, "
          "and the fields allowed for that record's own category."
        + "\nKnockdown Efficiency, RNAi Efficiency on Phenotype, and Gene Type are temporarily excluded "
          "because there is no frozen conversion rule from free text or numeric effects to "
          "their database classifications. Keep reported quantitative expression effects in "
          "relative_mrna_level and phenotype outcomes in phenotypic_result when those fields "
          "are allowed; never infer High, Medium, Low, Ineffective, or N/A."
        + "\nUse null rather than N/A for a missing database value."
    )
