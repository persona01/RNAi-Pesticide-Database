from __future__ import annotations

import unittest
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class AIReaderArchitectureGuardTests(unittest.TestCase):
    def test_removed_runtime_modules_stay_removed(self):
        removed = (
            ROOT / "backend" / "services" / "ai_article_search_aggregator.py",
            ROOT / "backend" / "services" / "ai_article_search_database.py",
            ROOT / "backend" / "services" / "ai_reader_curation.py",
            ROOT / "data" / "scripts" / "replay_ai_reader_report.py",
            ROOT / "backend" / "services" / "ai_reader_pipeline" / "contracts.py",
            ROOT / "backend" / "services" / "ai_reader_pipeline" / "evidence.py",
            ROOT / "backend" / "services" / "ai_reader_pipeline" / "experiment_graph.py",
            ROOT / "backend" / "services" / "ai_reader_pipeline" / "curation_grouping.py",
            ROOT / "backend" / "services" / "ai_reader_pipeline" / "projection.py",
            ROOT / "backend" / "services" / "ai_reader_pipeline" / "orchestrator.py",
            ROOT / "backend" / "services" / "ai_reader_pipeline" / "eligibility.py",
            ROOT / "backend" / "services" / "ai_reader_pipeline" / "flat_records.py",
            ROOT / "backend" / "api" / "research_routes.py",
            ROOT / "backend" / "backend_operator" / "research_repository.py",
            ROOT / "backend" / "workers" / "research_worker.py",
            ROOT / "backend" / "services" / "research_agents",
            ROOT / "backend" / "services" / "research_runtime",
            ROOT / "backend" / "config" / "ai_reader_research_rules.json",
            ROOT / "backend" / "scripts" / "migrations" / "ai_reader_v2.sql",
            ROOT / "data" / "tests" / "test_ai_article_search_processor_v2.py",
            ROOT / "data" / "tests" / "test_ai_article_search_routes_v2.py",
            ROOT / "data" / "tests" / "test_ai_article_search_worker_v2.py",
        )
        for path in removed:
            with self.subTest(path=path):
                self.assertFalse(path.exists(), f"legacy runtime module restored: {path}")

    def test_package_import_does_not_load_removed_graph_modules(self):
        backend = ROOT / "backend"
        script = (
            "import sys; import services.ai_reader_pipeline; "
            "forbidden={'contracts','evidence','experiment_graph','curation_grouping',"
            "'projection','orchestrator','flat_records'}; "
            "loaded={name.rsplit('.',1)[-1] for name in sys.modules "
            "if name.startswith('services.ai_reader_pipeline.')}; "
            "assert not forbidden.intersection(loaded), loaded"
        )
        subprocess.run(
            [sys.executable, "-c", script],
            cwd=backend,
            check=True,
            capture_output=True,
            text=True,
        )

    def test_processor_uses_current_contract_not_removed_flat_or_graph_paths(self):
        source = (ROOT / "backend" / "services" / "ai_article_search_processor.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("build_contract", source)
        self.assertNotIn("project_flat_records", source)
        self.assertNotIn("build_document_gene_aliases", source)
        self.assertNotIn("run_pipeline(", source)

    def test_identity_first_extraction_path_stays_removed(self):
        processor = (
            ROOT / "backend" / "services" / "ai_article_search_processor.py"
        ).read_text(encoding="utf-8")
        prompt = (
            ROOT / "backend" / "services" / "ai_article_search_prompt.py"
        ).read_text(encoding="utf-8")
        for source in (processor, prompt):
            for symbol in (
                "extract_identity_first_records",
                "build_identity_extraction_prompt",
                "build_enrichment_prompt",
                "_authoritative_identity",
                "_request_extraction_envelope",
            ):
                self.assertNotIn(symbol, source)
        self.assertEqual(1, processor.count("self.extract_records("))
        self.assertNotIn("empty-recovery", processor)
        self.assertNotIn('"extract_records" in self.__dict__', processor)

    def test_data_association_query_modules_remain_available(self):
        backend = ROOT / "backend"
        script = (
            "from services.data_association.graph_query import GraphQueryTool; "
            "from services.data_association.planner import FixedQueryPlanner; "
            "from services.data_association.providers import PublishedGraphProvider; "
            "from services.ai_assistant.graph_tools import execute_public_graph; "
            "assert GraphQueryTool and FixedQueryPlanner and PublishedGraphProvider and execute_public_graph"
        )
        subprocess.run(
            [sys.executable, "-c", script],
            cwd=backend,
            check=True,
            capture_output=True,
            text=True,
        )


if __name__ == "__main__":
    unittest.main()
