from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from services.ai_reader_pipeline.contract import build_contract
from services.ai_reader_pipeline.presentation import build_public_result
from services.fact_graph.compiler import compile_reader_graph
from services.fact_graph.db_mapper import map_database_row
from services.fact_graph.entities import CanonicalResolver
from services.fact_graph.fields import registry
from services.fact_graph.schema import validate_graph


def reader_run(*, taxid="7029", sequence="AUGC", pages=(2, 3), owner="GeneA"):
    contract = build_contract([{
        "category": "higs", "target_gene": "GeneA", "target_pest": "Example insect",
        "pest_taxonomy_id": taxid, "rna_sequence": sequence,
        "phenotypic_result": "50% mortality", "transgenic_site": "leaf",
        "owner_binding": {"target_genes": [owner], "source_quote": f"{owner}: 50% mortality"},
    }], field_registry=registry(), candidate_contexts=[{
        "candidate_id": "w001-r001", "source_pages": list(pages),
        "source_window": f"{owner}: 50% mortality",
    }])
    return dict(schema_version="ai-reader-entry-evidence", document_id="sha256:" + "a" * 64,
                pipeline_version="ai-reader-pipeline", policy_version="ai-reader-policy",
                entries=contract.entries, evidence_variants=contract.evidence_variants,
                db_projections=contract.projections)


class FactGraphCompilerTests(unittest.TestCase):
    def test_dual_projection_identity_fields_and_sources(self):
        run = reader_run()
        original = deepcopy(run)
        graph = compile_reader_graph(run, submission_id=17)
        variant = next(node for node in graph["nodes"] if node["node_type"] == "evidence_variant")
        projection = run["db_projections"][0]
        self.assertEqual(projection["record"], variant["payload"]["record"])
        self.assertEqual(projection["entry_id"], variant["payload"]["entry_id"])
        self.assertEqual(projection["evidence_variant_id"], variant["payload"]["evidence_variant_id"])
        self.assertIn("Transgenic  Site", projection["record"])
        self.assertEqual("leaf", variant["payload"]["logical_record"]["transgenic_site"])
        edge = next(e for e in graph["edges"] if e["predicate"] == "VARIANT_REPORTS_OUTCOME")
        sources = {source["source_id"]: source for source in graph["sources"]}
        self.assertEqual({2, 3}, {sources[s]["page"] for s in edge["source_ids"]})
        self.assertTrue(all(sources[s]["logical_field"] == "phenotypic_result" for s in edge["source_ids"]))
        self.assertEqual(original, run)

    def test_canonical_gene_taxon_scope_and_ambiguity(self):
        resolver = CanonicalResolver([dict(namespace="ncbi_gene", canonical_id="123", label="GeneA",
                                           taxon_scope=f"taxon:ncbi_taxonomy:{taxid}", status="verified")
                                      for taxid in ("7029", "7030")])
        first = compile_reader_graph(reader_run(taxid="7029"), submission_id=17, resolver=resolver)
        second = compile_reader_graph(reader_run(taxid="7030"), submission_id=18, resolver=resolver)
        genes = [next(n["node_id"] for n in g["nodes"] if n["node_type"] == "gene") for g in (first, second)]
        self.assertNotEqual(*genes)
        unresolved = compile_reader_graph(reader_run(taxid="unknown"), submission_id=19, resolver=resolver)
        self.assertFalse(any(n["node_type"] == "gene" for n in unresolved["nodes"]))
        self.assertTrue(any(n["node_type"] == "unresolved_gene" for n in unresolved["nodes"]))

    def test_missing_or_ambiguous_sequence_is_never_canonical(self):
        for sequence in ("", "N/A", "NNNN"):
            with self.subTest(sequence=sequence):
                graph = compile_reader_graph(reader_run(sequence=sequence), submission_id=17)
                self.assertFalse(any(n["node_type"] == "rna_sequence" for n in graph["nodes"]))
                self.assertTrue(all(n["node_id"].startswith("entry:17:") for n in graph["nodes"] if n["node_type"] == "entry"))

    def test_grounded_owner_mismatch_blocks_even_injected_measurement(self):
        graph = compile_reader_graph(reader_run(owner="GeneB"), submission_id=17)
        cpr = graph["internal_result"]
        cpr["measurements"] = [dict(measurement_id="injected", evidence_variant_id=cpr["evidence_variants"][0]["evidence_variant_id"],
                                    logical_field="phenotypic_result", value="50% mortality", usable=True)]
        graph = compile_reader_graph(cpr, submission_id=17)
        self.assertFalse(any(e["predicate"] == "VARIANT_REPORTS_OUTCOME" for e in graph["edges"]))

    def test_recompile_is_identical_candidate_ids_are_not_graph_identity(self):
        run = reader_run()
        first = compile_reader_graph(run, submission_id=17)
        self.assertEqual(first, compile_reader_graph(first["internal_result"], submission_id=17))
        run["evidence_variants"][0]["candidate_id"] = "w999-r999"
        second = compile_reader_graph(run, submission_id=17)
        for key in ("nodes", "edges", "sources", "build_id"):
            self.assertEqual(first[key], second[key])

    def test_public_envelope_does_not_leak_internal_facts(self):
        run = reader_run()
        run["diagnostics"] = {"secret": "RAW DIAGNOSTICS", "source_window": "RAW WINDOW"}
        graph = compile_reader_graph(run, submission_id=17)
        public = build_public_result(graph["internal_result"], classification={}, document={})
        rendered = json.dumps(public)
        for secret in ("RAW DIAGNOSTICS", "RAW WINDOW", "source_quote", "source_locators", "owner_binding"):
            self.assertNotIn(secret, rendered)
        self.assertEqual("ai-reader-result", public["schema_version"])
        self.assertEqual(run["db_projections"], public["display_records"])

    def test_projection_mismatch_and_dangling_source_rejected(self):
        run = reader_run()
        run["db_projections"][0] = deepcopy(run["db_projections"][0])
        run["db_projections"][0]["record"]["Target Gene"] = "WrongGene"
        with self.assertRaisesRegex(ValueError, "disagree"):
            compile_reader_graph(run, submission_id=17)
        graph = compile_reader_graph(reader_run(), submission_id=17)
        graph["edges"][0]["source_ids"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "source"):
            validate_graph(graph)

    def test_entry_identity_cannot_disagree_with_source_record(self):
        for field, value in (("target_genes", ["wrongGene"]), ("rna_sequence", "AAAA")):
            run = reader_run()
            run["entries"][0][field] = value
            with self.assertRaisesRegex(ValueError, "identity disagree"):
                compile_reader_graph(run, submission_id=17)
        with self.assertRaisesRegex(ValueError, "SHA256 disagrees"):
            compile_reader_graph(reader_run(), submission_id=17, document_sha256="b" * 64)

    def test_duplicate_variant_quality_stays_aligned_with_table_projection(self):
        record = {"category": "sigs", "target_gene": "GeneA", "rna_sequence": "ATGC",
                  "owner_binding": {"target_genes": ["GeneA"], "source_quote": "GeneA"}}
        result = build_contract([record, record], field_registry=registry(), candidate_contexts=[
            {"source_pages": [1], "source_window": "GeneA"},
            {"source_pages": [2], "source_window": "unverified quote"},
        ])
        self.assertEqual(1, len(result.evidence_variants))
        self.assertEqual("needs_review", result.evidence_variants[0]["validation_status"])
        self.assertEqual(result.evidence_variants[0]["validation_status"], result.projections[0]["validation_status"])

    def test_measurement_cannot_borrow_another_field_or_document_source(self):
        cpr = compile_reader_graph(reader_run(), submission_id=17)["internal_result"]
        wrong_source = next(s for s in cpr["source_locators"] if s["logical_field"] == "rna_sequence")
        cpr["measurements"][0]["source_ids"] = [wrong_source["source_id"]]
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            compile_reader_graph(cpr, submission_id=17)
        wrong_source["document_id"] = "another-paper"
        with self.assertRaisesRegex(ValueError, "scope mismatch"):
            compile_reader_graph(cpr, submission_id=17)

    def test_outcome_identity_does_not_depend_on_source_order(self):
        first = compile_reader_graph(reader_run(pages=(3, 7)), submission_id=17)
        second = compile_reader_graph(reader_run(pages=(7, 3)), submission_id=17)
        for key in ("nodes", "edges", "sources"):
            self.assertEqual(first[key], second[key])

    def test_link_sources_must_exist(self):
        graph = compile_reader_graph(reader_run(), submission_id=17)
        graph["entity_links"][0]["payload"]["source_ids"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "link source"):
            validate_graph(graph)

    def test_canonical_resolution_is_saved_for_offline_rebuilding(self):
        resolver = CanonicalResolver([dict(namespace="ncbi_gene", canonical_id="123", label="GeneA",
                                           taxon_scope="taxon:ncbi_taxonomy:7029", status="verified")])
        graph = compile_reader_graph(reader_run(), submission_id=17, resolver=resolver)
        self.assertEqual(graph, compile_reader_graph(graph["internal_result"], submission_id=17))

    def test_explicit_experiment_arm_measurement_references_are_validated(self):
        cpr = compile_reader_graph(reader_run(), submission_id=17)["internal_result"]
        cpr["experiments"] = [{"experiment_id": "exp-1"}]
        cpr["arms"] = [{"arm_id": "arm-1", "experiment_id": "exp-1"}]
        cpr["measurements"][0]["arm_id"] = "arm-1"
        graph = compile_reader_graph(cpr, submission_id=17)
        self.assertEqual(cpr["arms"], graph["internal_result"]["arms"])
        cpr["arms"][0]["experiment_id"] = "missing"
        with self.assertRaisesRegex(ValueError, "unknown experiment"):
            compile_reader_graph(cpr, submission_id=17)

    def test_database_mapper_uses_registry_for_all_five_tables(self):
        for category in ("sigs", "higs", "migs", "vigs", "others"):
            with self.subTest(category=category):
                row = {"row_id": 5, "Target Gene": "GeneA", "Pest Taxonomy ID": "7029", "RNA Pesticide sequence": "AUGC"}
                if category == "higs":
                    row["Transgenic  Site"] = "leaf"
                graph = map_database_row(category, row)
                record = next(n for n in graph["nodes"] if n["node_type"] == "database_record")
                self.assertEqual(f"record:{category}:5", record["node_id"])
                self.assertTrue(all(s["precision"] == "row" for s in graph["sources"]))
                if category == "higs":
                    self.assertEqual("leaf", record["payload"]["logical_record"]["transgenic_site"])
        with self.assertRaises(ValueError):
            map_database_row("sigs", {"ID": "display-id"})

    def test_real_paper_golden_is_reproducible(self):
        fixture_dir = ROOT / "tests/fixtures/fact_graph"
        run = json.loads((fixture_dir / "real_submission.input.json").read_text(encoding="utf-8"))
        graph = compile_reader_graph(run, submission_id=900001)
        golden = json.loads((fixture_dir / "real_submission.graph.json").read_text(encoding="utf-8"))
        self.assertEqual(golden, graph)
        self.assertEqual(graph, compile_reader_graph(graph["internal_result"], submission_id=900001))


if __name__ == "__main__":
    unittest.main()
