"""Compact prompts for the AI Reader extraction workflow."""
from __future__ import annotations
from typing import Any, Iterable

PROMPT_VERSION = "ai-reader-prompt-compact-v7-quick-review"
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
Extract database rows from the supplied RNAi paper text. Use only information reported by this paper, use concise English source wording, omit database fields when their value is absent, and never invent or import facts from cited studies.
Do not extract Acknowledgements/Acknowledgments, References, Bibliography, Literature Cited, or facts that appear only in citations. If a supplied page contains both article content and one of those sections, use only the article content before that section heading.
Return only experiments eligible for the RNAi pesticide database: an intended target RNAi treatment, an independent target treatment, or an eligible optimization of a target RNAi treatment. A target treatment remains eligible when it reports no significant effect, no mortality, or ineffective silencing.
Exclude negative-control, positive control, reference control, water-only or water control, vehicle control, untreated control, carrier-only control, non-target-gene control, comparator or baseline-only treatment, safety or biosafety experiment, and non-target organism experiment; do not return them as database records. Determine role from the experiment's purpose, not merely from whether RNA was administered or an effect was observed. A treated target experiment may report a comparison with a control: mentioning that comparison does not make the treated target record a control record.
Return one record per experiment. Within the same experiment, combine different treatment conditions, including formulations, delivery or feeding materials, doses, developmental stages, exposure durations and observation times, into that experiment's single record. Keep each reported condition explicitly associated with its own result in the allowed database fields; do not average results, select only the strongest effect, or mix values between conditions. Multiple measured outcomes from the same experiment belong in the same record. Keep independent experiments, different target species, different target-gene combinations and explicitly distinct RNA sequences separate.
Consolidate repeated descriptions of the same experiment across the abstract, methods, results, figure captions and discussion. When the same experiment has multiple incomplete or overlapping records, retain only the most complete record supported by the supplied text and discard the less complete duplicates. Prefer the record that most fully specifies the experimental subject, treatment conditions and associated outcomes. Missing information in a shorter description does not establish a different experiment. Do not preserve extra partial records merely because a condition, observation time or outcome is absent from one description. Never borrow a value from an unrelated experiment to fill a blank, and never invent a link between independent experiments.
Target Pest, Target Gene, and RNA Type in a record must belong to the same treatment. Preserve the exact gene symbol and subtype suffix. A co-silenced gene is target information, not Delivery Material. RNA production primers may populate an allowed production field; qRT-PCR primers may not.
Entry identity is the normalized target-gene set plus the reported RNA sequence itself. Different target-gene combinations are different entries, including every distinct double-gene or triple-gene combination. Punctuation such as plus signs, semicolons, commas, or “and” may separate members of the same target-gene set; punctuation alone must not create a new entry. When the RNA sequence is not reported, leave it null; do not infer sequence identity, but do not create additional records for repeated descriptions of an experiment that the paper identifies as the same experiment.
Every record must include owner_binding with target_genes and measured_genes only. target_genes is an array containing the complete gene combination that owns the experiment and its reported outcomes. measured_genes is an array of all genes directly measured by the molecular results in that record and may be empty. Keep separate molecular values from the same experiment in one record, explicitly labeling each value with its measured gene and condition; never compress several member-gene values into one unlabeled value or create an extra record solely for each measured gene. Never assign a single-gene result or another experiment's result to a double-gene or triple-gene owner.
Category is selected separately for every record from final pest exposure. Direct injection, immersion, external feeding, spray, petiole uptake, and purified RNA are sigs; RNA-expressing plant tissue is higs; live microbial delivery is migs; infectious viral delivery is vigs. Production context alone must not determine category.
Do not put injection, spray, feeding, or uptake wording in Delivery Material. Delivery Material is the RNA carrier or formulation; bare dsRNA is not a carrier.
Return one JSON object with status, records, reason and optional publication, experiments, arms, measurements, report_data. status is success when records is nonempty; otherwise no_evidence with a brief reason. Use null reason on success. Omit absent fields and empty optional collections. Never return a top-level array.
report_data is optional same-pass information for a short paper report. All its descriptions, endpoint names, labels and conditions must be in English, regardless of source language; preserve scientific identifiers, values and units. Its keys are biological_effect, dose_and_time, statistics, use_conditions (brief factual method descriptions, not quality scores) and observations (numeric treatment or control measurements explicitly stated in this text). Describe reported controls, sample size, independent replicates, measured endpoints, statistical tests and experimental environment only when available. observations items use experiment (local descriptive name), treatment (formulation/group name excluding the varying dose/time), target_pest, target_gene, stage, application_method, delivery_material, exposure_duration, conditions, control, endpoint, value (one reported number), unit, and optional dose,dose_unit,observation_time,observation_time_unit,challenge_interval,challenge_interval_unit,n,replicates. observation_time is time after exposure starts; challenge_interval is the interval from application to pest exposure/pathogen inoculation, never the observation duration. Include all explicitly reported comparable dose/time points, including ineffective outcomes. Keep different experiments and conditions distinct; omit unknown fields. Do not estimate numbers from figure images, convert units, interpolate, infer values from a range, infer significance, or repeat prose as numbers. Do not include molecular expression measurements as pesticide biological-effect observations. Controls can appear here but never as database records. Do not put identifiers, pages, quotations or source links in report_data.
publication contains reported title, doi, year and journal only. Extract it only when requested. experiments contain experiment_id (local label) and a brief description sufficient to distinguish experiments. arms contain arm_id, experiment_id, role (treatment or control), a brief distinguishing description and optional control_arm_id for an explicitly reported comparison. Controls belong only in arms, never in database records.
measurements annotate existing records: candidate_id (one-based records array position as a string), logical_field (an allowed outcome database field), and arm_id or experiment_id when reported. Do not repeat measurement values: the server inherits them from records.
Outside report_data, do not output page numbers, source quotes, source_locators, source_ids, extra unit/timepoint/conditions fields, author_claims or unresolved_items. Do not infer missing links. Preserve reported doses, exposure durations and result values within the allowed database fields; do not restate them in contextual collections. No narrative explanations or redundant summaries.
Each record must contain category, owner_binding, plus only the allowed database field keys listed below. Do not add any other record keys.
After extraction and before returning the final JSON, perform one quick review of all extracted records. Merge records describing the same experiment or entry in different sections of the supplied text, following the experiment and entry distinctions above. Retain only the most complete supported record for each duplicate group, preserving the associations between treatment conditions and results. After consolidation, update any measurements candidate_id values to the final one-based records array positions. Return only the reviewed JSON; do not output the review process."""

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
        + "\nOmit missing database values rather than emitting null or N/A for every field."
    )
