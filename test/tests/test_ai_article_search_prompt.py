from __future__ import annotations
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_article_search_prompt import (
    PROMPT_VERSION, build_core_policy,
    build_extraction_prompt,
    normalize_categories,
)

class AIArticleSearchPromptTests(unittest.TestCase):
    def test_core_policy_requests_database_rows_without_internal_graph_objects(self):
        policy = build_core_policy().lower()

        self.assertIn("database rows", policy)
        self.assertIn("one record", policy)
        for forbidden in (
            "observations",
            "measurements",
            "candidate_id",
            "treatment_arm_id",
            "experiment_group_id",
            "record_role",
            '"evidence":',
            "source_pages",
        ):
            self.assertNotIn(forbidden, policy)

    def test_core_policy_is_versioned_grounded_and_excludes_back_matter(self):
        policy = build_core_policy()
        self.assertEqual("ai-reader-prompt", PROMPT_VERSION)
        for phrase in (
            "Return null",
            "Never invent",
            "English",
            "qRT-PCR",
            "Acknowledgements",
            "References",
            "Bibliography",
            "Literature Cited",
            "only the article content before that section heading",
        ):
            self.assertIn(phrase.lower(), policy.lower())

    def test_core_policy_excludes_control_safety_and_non_target_rows(self):
        policy = build_core_policy().lower()
        for phrase in (
            "negative-control",
            "water-only",
            "biosafety",
            "non-target organism",
            "do not return them as database records",
        ):
            self.assertIn(phrase, policy)

        self.assertIn("comparison with a control", policy)
        self.assertIn("does not make the treated target record a control record", policy)

    def test_core_policy_defines_complete_eligibility_roles(self):
        policy = build_core_policy().lower()
        for phrase in (
            "intended target",
            "independent target",
            "eligible optimization",
            "positive control",
            "reference control",
            "vehicle control",
            "untreated control",
            "carrier-only control",
            "comparator",
            "safety",
            "biosafety",
            "non-target",
        ):
            self.assertIn(phrase, policy)

        self.assertIn("no significant effect", policy)
        self.assertIn("remains eligible", policy)

    def test_core_policy_requires_limited_merge_without_cross_record_fill(self):
        policy = build_core_policy().lower()
        self.assertIn("every shared populated identity and treatment value agrees", policy)
        self.assertIn("missing versus populated treatment-boundary value", policy)
        self.assertIn("preserve separate partial records", policy)
        self.assertIn("never borrow a value from another record", policy)

    def test_core_policy_binds_database_identity_to_one_treatment(self):
        policy = build_core_policy().lower()
        self.assertIn("must belong to the same treatment", policy)
        self.assertIn("exact gene symbol", policy)
        self.assertIn("subtype suffix", policy)

    def test_core_policy_separates_treatment_boundaries(self):
        policy = build_core_policy().lower()
        for phrase in (
            "different formulations",
            "delivery or feeding materials",
            "doses",
            "developmental stages",
            "rna sequences or lengths",
            "independently tested treatments",
        ):
            self.assertIn(phrase, policy)

    def test_core_policy_assigns_category_per_record_by_final_exposure(self):
        policy = build_core_policy().lower()
        self.assertIn("selected separately for every record", policy)
        self.assertIn("infectious viral delivery is vigs", policy)
        self.assertIn("production context alone must not determine category", policy)

    def test_extraction_prompt_lists_database_fields_and_excludes_derived_fields(self):
        registry = {
            "base_fields": {
                "target_pest": {"db_column": "Target Pest"},
                "target_gene": {"db_column": "Target Gene"},
                "pest_taxonomy_id": {"db_column": "Pest Taxonomy ID"},
            },
            "specific_fields": {
                "sigs": {"dosage": {"db_column": "Dosage"}},
                "higs": {"vector": {"db_column": "Vector"}},
            },
        }
        prompt = build_extraction_prompt(registry, ["SIGS", "higs", "invalid"])
        self.assertIn("target_pest: Target Pest", prompt)
        self.assertIn("dosage: Dosage", prompt)
        self.assertIn("vector: Vector", prompt)
        self.assertNotIn("pest_taxonomy_id", prompt)
        self.assertLess(len(prompt), 6000)

    def test_extraction_prompt_excludes_unfrozen_efficiency_enums(self):
        registry = {
            "base_fields": {
                "knockdown_efficiency": {
                    "db_column": "Knockdown Efficiency",
                    "enums": ["High", "Medium", "Low"],
                },
                "relative_mrna_level": {"db_column": "Relative mRNA Level"},
                "rnai_efficiency_on_phenotype": {
                    "db_column": "RNAi Efficiency on Phenotype",
                    "enums": ["High", "Medium", "Low", "Ineffective", "N/A"],
                },
                "phenotypic_result": {"db_column": "Phenotypic Result"},
            },
            "specific_fields": {},
        }

        prompt = build_extraction_prompt(registry, ["sigs"]).lower()

        self.assertNotIn("- knockdown_efficiency:", prompt)
        self.assertNotIn("- rnai_efficiency_on_phenotype:", prompt)
        self.assertIn("relative_mrna_level", prompt)
        self.assertIn("phenotypic_result", prompt)
        self.assertIn("no frozen conversion rule", prompt)

    def test_extraction_prompt_suspends_gene_type_and_shows_frozen_enum_values(self):
        registry = {
            "base_fields": {
                "gene_type": {
                    "db_column": "Gene Type",
                    "roles": ["enum"],
                    "ai_reader_validation": {"mode": "suspended"},
                },
                "rna_type": {
                    "db_column": "RNA Type",
                    "enums": ["dsRNA", "siRNA", "hpRNA", "miRNA"],
                    "ai_reader_validation": {
                        "mode": "closed_enum_with_aliases",
                        "aliases": {"double-stranded RNA": "dsRNA"},
                    },
                },
            },
            "specific_fields": {},
        }

        prompt = build_extraction_prompt(registry, ["sigs"]).lower()

        self.assertNotIn("- gene_type:", prompt)
        self.assertIn("- rna_type: rna type", prompt)
        self.assertIn("allowed values: dsrna, sirna, hprna, mirna", prompt)
        self.assertIn("double-stranded rna", prompt)

    def test_extraction_prompt_allows_only_category_and_registry_fields(self):
        prompt = build_extraction_prompt(
            {
                "base_fields": {"target_gene": {"db_column": "Target Gene"}},
                "specific_fields": {"sigs": {"dosage": {"db_column": "Dosage"}}},
            },
            ["sigs"],
        ).lower()

        self.assertIn("category, owner_binding, plus only the allowed database field keys", prompt)
        self.assertIn("target_gene: target gene", prompt)
        self.assertIn("dosage: dosage", prompt)
        for forbidden in (
            "observations",
            "measurements",
            "candidate_id",
            "treatment_arm_id",
            "experiment_group_id",
            "record_role",
            '"evidence":',
            "source_pages",
        ):
            self.assertNotIn(forbidden, prompt)

    def test_extraction_prompt_routes_specific_fields_by_each_record_category(self):
        prompt = build_extraction_prompt(
            {
                "base_fields": {"target_gene": {"db_column": "Target Gene"}},
                "specific_fields": {
                    "sigs": {"dosage": {"db_column": "Dosage"}},
                    "higs": {"vector": {"db_column": "Vector"}},
                },
            },
            ["sigs", "higs"],
        )

        self.assertIn("Fields allowed for every category:", prompt)
        self.assertIn("Fields allowed only when category=sigs:", prompt)
        self.assertIn("Fields allowed only when category=higs:", prompt)
        self.assertIn("A record may use only category", prompt)

    def test_category_normalization_is_ordered_and_strict(self):
        self.assertEqual(["sigs", "higs"], normalize_categories(["SIGS", "bad", "higs", "sigs"]))

    def test_prompt_requires_owner_identity_without_making_quotes_a_gate(self):
        prompt = build_core_policy().lower()

        self.assertIn("owner_binding", prompt)
        self.assertIn("target-gene set", prompt)
        self.assertIn("different target-gene combinations are different entries", prompt)
        self.assertIn("missing source_quote does not invalidate", prompt)
        self.assertIn("dose, delivery, formulation, or duration does not change entry identity", prompt)
        self.assertIn("one evidence record per measured gene", prompt)
        self.assertIn("never compress several member-gene values", prompt)

if __name__ == "__main__":
    unittest.main()
