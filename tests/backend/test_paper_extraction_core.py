"""Tests for the new paper extraction path (document cut, validation, assembly, service)."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import fitz
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.paper_extraction.assemble import assemble, identity_of  # noqa: E402
from services.paper_extraction.document import Page, split_back_matter  # noqa: E402
from services.paper_extraction.service import (  # noqa: E402
    ExtractionOptions, document_checks, dosage_mixes_preparations, extract,
)
from services.paper_extraction.validate import (  # noqa: E402
    check_mixed_entry, check_value, parse_position, validate,
)


def _page(number: int, text: str) -> Page:
    return Page(number=number, text=text)


# ---------------------------------------------------------------- document


def test_cuts_acknowledgements_and_keeps_preceding_text() -> None:
    pages = [
        _page(1, "Body sentence one.\nAcknowledgements\nThanks to the team."),
        _page(2, "References\n[1] Author. Title."),
    ]
    body, cut_page, reason, kept, excluded, figures = split_back_matter(pages)
    assert [p.number for p in body] == [1]
    assert body[0].text.strip() == "Body sentence one."
    assert (cut_page, reason) == (1, "acknowledgements")
    assert excluded > 0 and kept > 0 and figures == []


def test_heading_numbering_and_punctuation_are_ignored() -> None:
    pages = [_page(4, "7. REFERENCES:\n[1] Author. Title.")]
    body, cut_page, reason, *_ = split_back_matter(pages)
    assert body == []
    assert cut_page == 4 and reason == "references"


def test_reference_heading_accepts_variants() -> None:
    for heading in ("References Cited", "References and Notes", "Bibliography", "Literature Cited"):
        pages = [_page(2, f"{heading}\n[1] Author. Title.")]
        body, cut_page, reason, *_ = split_back_matter(pages)
        assert cut_page == 2, heading
        assert body == [], heading


def test_figure_captions_after_the_cut_bring_their_pages_back() -> None:
    pages = [
        _page(1, "Body sentence."),
        _page(2, "References\n[1] Author. Title."),
        _page(3, "Figure 4 Survival of whiteflies.\nFigure 5 Model."),
    ]
    body, cut_page, reason, kept, excluded, figures = split_back_matter(pages)
    assert [p.number for p in body] == [1]
    assert figures == [3]
    assert cut_page == 2 and reason == "references"


# ---------------------------------------------------------------- positions


def test_parse_position_forms() -> None:
    assert parse_position("p6 「row label」「col header」") == {
        "kind": "cell", "page": 6, "labels": ["row label", "col header"]}
    assert parse_position("p3 s2") == {"kind": "sentence", "page": 3, "sentence": 2}
    assert parse_position("p9")["kind"] == "page"
    assert parse_position("nonsense") is None


def test_value_must_appear_on_the_claimed_page() -> None:
    page_text = "Mortality reached 45% at 72 h after treatment."
    ok, reason = check_value(page_text, "45%", {"kind": "page", "page": 1, "labels": []})
    assert ok and reason == "ok"
    ok, reason = check_value(page_text, "87%", {"kind": "page", "page": 1, "labels": []})
    assert not ok and reason == "value_not_on_page"


def test_sentence_position_is_checked_inside_that_sentence() -> None:
    page_text = "First sentence. Second sentence has 45%. Third one."
    ok, _ = check_value(page_text, "45%", {"kind": "sentence", "page": 1, "sentence": 2})
    assert ok
    # Outside its sentence the number is still on the page, so it passes at page level.
    ok, reason = check_value(page_text, "45%", {"kind": "sentence", "page": 1, "sentence": 1})
    assert ok and reason == "numbers_verified"


def test_cell_position_needs_the_value_near_its_labels() -> None:
    page_text = "TaRy dsRNA-CS-TPP 1750 ng/day | 72 h | 45% | 60%"
    position = {"kind": "cell", "page": 1, "labels": ["TaRy dsRNA-CS-TPP 1750 ng/day", "72 h"]}
    ok, _ = check_value(page_text, "45%", position)
    assert ok
    far_text = "TaRy dsRNA-CS-TPP 1750 ng/day and 72 h " + ("padding " * 200) + "45%"
    ok, reason = check_value(far_text, "45%", position)
    assert not ok and reason == "value_not_near_anchor"


def test_long_fragment_only_needs_five_consecutive_words() -> None:
    page = ("Methods: insects were reared on artificial diet for the assay. "
            "Mortality reached 45% after 72 h of feeding on dsRNA.")
    fragment = "mortality reached 45% after 72 h of feeding but the rest of this sentence differs"
    ok, status = check_value(page, "45%", {"kind": "cell", "page": 1, "labels": [fragment]})
    assert ok and status in {"ok", "anchor_verified"}


def test_text_value_may_be_written_in_database_wording() -> None:
    page = "Aphids were allowed to feed on transgenic plants expressing dsRNA."
    ok, status = check_value(page, "in planta RNAi", {
        "kind": "cell", "page": 1,
        "labels": ["aphids were allowed to feed on transgenic plants"]})
    assert ok and status == "anchor_verified"


def test_mixed_entry_format() -> None:
    ok, _ = check_mixed_entry("45% (mortality) @ p6 「row」「col」 missing: duration")
    assert ok
    ok, reason = check_mixed_entry("45% mortality at 72 h, dose unknown")
    assert not ok and reason == "entry_format"
    ok, reason = check_mixed_entry("45% (mortality) @ p6 「row」「col」")
    assert not ok and reason == "entry_format"


# ---------------------------------------------------------------- validation


def _payload(record: dict) -> dict:
    return {"records": [record], "unattached": []}


def test_record_without_target_gene_is_rejected() -> None:
    payload = _payload({
        "target_pest": "Bemisia tabaci",
        "positions": {"target_pest": "p1 s1"},
        "mixed": "45% (mortality) @ p1 「row」「col」 missing: target_gene",
    })
    result = validate(payload, {1: "Bemisia tabaci 45% row col"})
    assert result.stats["records_rejected"] == 1
    assert result.stats["records_kept"] == 0


def test_missing_position_is_reported_per_field() -> None:
    payload = _payload({
        "target_gene": "RyR",
        "duration": "72 h",
        "positions": {},
    })
    result = validate(payload, {1: "RyR 72 h"})
    reasons = {(item["field"], item["reason"]) for item in result.issues}
    assert ("target_gene", "position_missing") in reasons
    assert ("duration", "position_missing") in reasons
    assert result.stats["records_kept"] == 1


def test_each_outcome_is_checked_against_its_own_position() -> None:
    payload = _payload({
        "target_gene": "RyR",
        "outcomes": [
            {"field": "phenotypic_result", "label": "mortality",
             "text": "62%", "position": "p1 「mortality 62% after 10 days」"},
            {"field": "phenotypic_result", "label": "reproduction",
             "text": "reduced by 50%", "position": "p1 「offspring were counted」"},
        ],
        "positions": {},
    })
    result = validate(payload, {1: "mortality 62% after 10 days; offspring were counted"})
    outcomes = result.records[0]["outcomes"]
    assert outcomes[0]["status"] == "ok"
    assert outcomes[1]["status"] == "value_not_on_page"
    reasons = [(item["field"], item["reason"]) for item in result.issues]
    assert ("phenotypic_result", "position_missing") not in reasons


# ---------------------------------------------------------------- assembly


def _validated(**fields) -> dict:
    positions = {name: "p1 s1" for name in fields}
    return {"fields": fields, "positions": positions, "mixed": "", "checks": {}, "issues": []}


def test_records_with_the_same_identity_merge_complementary_fields() -> None:
    a = _validated(category="sigs", target_gene="RyR", target_pest="Tuta absoluta",
                   duration="72 h", phenotypic_result="45% mortality")
    b = _validated(category="sigs", target_gene="RyR", target_pest="Tuta absoluta",
                   duration="72 h", delivery_material="CS-TPP nanoparticle")
    result = assemble([a, b])
    assert result.stats["rows_out"] == 1
    row = result.rows[0]["record"]
    assert row["Phenotypic Result"] == "45% mortality"
    assert row["Delivery Material"] == "CS-TPP nanoparticle"


def test_different_duration_is_a_different_row() -> None:
    a = _validated(target_gene="RyR", target_pest="Tuta absoluta", duration="72 h")
    b = _validated(target_gene="RyR", target_pest="Tuta absoluta", duration="48 h")
    assert assemble([a, b]).stats["rows_out"] == 2


def test_gene_order_does_not_change_identity() -> None:
    a = _validated(target_gene="MpAQP1 + MpSUC1", target_pest="Myzus persicae")
    b = _validated(target_gene="mp suc1, MpAQP1", target_pest="Myzus persicae")
    assert identity_of(a["fields"]) == identity_of(b["fields"])


def test_doses_merge_into_one_cell_and_conflicts_are_kept() -> None:
    a = _validated(category="sigs", target_gene="RyR", target_pest="Tuta absoluta",
                   duration="72 h", dosage="1750 ng/day", phenotypic_result="45% mortality")
    b = _validated(category="sigs", target_gene="RyR", target_pest="Tuta absoluta",
                   duration="72 h", dosage="5000 ng/day", phenotypic_result="62% mortality")
    result = assemble([a, b])
    assert result.stats["rows_out"] == 1
    row = result.rows[0]["record"]
    assert row["Dosage"] == "1750 ng/day, 5000 ng/day"
    assert row["Phenotypic Result"] == "45% mortality"
    assert result.conflicts and result.conflicts[0]["alternative"] == "62% mortality"


def test_field_belonging_to_another_table_is_dropped() -> None:
    payload = _payload({
        "category": "higs",
        "target_gene": "MpAQP1",
        "microbe": "Agrobacterium tumefaciens",
        "transgenic_plant": "Nicotiana benthamiana",
        "positions": {"target_gene": "p1 「MpAQP1」",
                      "transgenic_plant": "p1 「Nicotiana benthamiana」"},
    })
    result = validate(payload, {1: "MpAQP1 Nicotiana benthamiana"})
    fields = result.records[0]["fields"]
    assert "microbe" not in fields
    assert fields["transgenic_plant"] == "Nicotiana benthamiana"
    reasons = {(item["field"], item["reason"]) for item in result.issues}
    assert ("microbe", "field_not_allowed_for_category") in reasons


def test_sigs_record_cannot_carry_application_method() -> None:
    payload = _payload({
        "category": "sigs",
        "target_gene": "RyR",
        "application_method": "injection",
        "positions": {"target_gene": "p1 「RyR」"},
    })
    result = validate(payload, {1: "RyR"})
    assert "application_method" not in result.records[0]["fields"]


def test_outcomes_are_joined_into_one_cell_and_kept_separately() -> None:
    a = _validated(target_gene="RyR", target_pest="Tuta absoluta", duration="72 h")
    a["outcomes"] = [{"field": "phenotypic_result", "label": "osmotic pressure",
                      "text": "increased", "position": "p6 「a」", "status": "ok"}]
    b = _validated(target_gene="RyR", target_pest="Tuta absoluta", duration="72 h")
    b["outcomes"] = [{"field": "phenotypic_result", "label": "reproduction",
                      "text": "reduced", "position": "p7 「b」", "status": "ok"}]
    result = assemble([a, b])
    assert result.stats["rows_out"] == 1
    row = result.rows[0]
    assert row["record"]["Phenotypic Result"] == "osmotic pressure: increased; reproduction: reduced"
    assert len(row["outcomes"]) == 2
    assert result.stats["outcomes"] == 2


def test_outcomes_carry_no_treatment_fields_of_their_own() -> None:
    a = _validated(category="sigs", target_gene="MpAQP1", target_pest="Myzus persicae")
    a["outcomes"] = [{
        "field": "relative_mrna_level", "label": "knockdown",
        "text": "significantly reduced relative to the GFP control",
        "position": "p5 「a」", "status": "ok"}]
    result = assemble([a])
    assert result.rows[0]["record"]["Relative mRNA Level"] == (
        "knockdown: significantly reduced relative to the GFP control")
    assert sorted(result.rows[0]["outcomes"][0]) == ["field", "label", "position",
                                                    "status", "text"]


# ---------------------------------------------------------------- end to end


def _make_pdf(path: str) -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Tuta absoluta larvae were fed dsRNA.")
    page.insert_text((72, 100), "Mortality reached 45% at 72 h.")
    page2 = doc.new_page()
    page2.insert_text((72, 72), "References")
    page2.insert_text((72, 100), "[1] Author. Title. Journal.")
    doc.save(path)
    doc.close()


def test_bridge_builds_reader_payload_from_extraction_result() -> None:
    from services.paper_extraction import bridge

    result = {
        "schema_version": "paper-extraction-result-v1",
        "prompt_version": "paper-extraction-prompt-v7",
        "document": {"path": "paper.pdf"},
        "summary": {"rows": 1},
        "display_records": [{
            "record": {"Category": "sigs", "Target Pest": "Myzus persicae",
                       "Target Gene": "RyR", "RNA Type": "dsRNA",
                       "Dosage": "100 ng", "Duration": "48 h"},
            "positions": {"target_gene": "p1 「RyR」"},
            "outcomes": [], "mixed": "",
        }],
    }
    envelope, _graph, public = bridge.build_payload(
        result, submission_id=7, source_file="paper.pdf", sha256="a" * 64)

    assert envelope["schema_version"] == "ai-reader-entry-evidence"
    assert len(envelope["db_projections"]) == 1
    variant_id = envelope["evidence_variants"][0]["evidence_variant_id"]
    assert public["schema_version"] == "ai-reader-result"
    assert public["display_records"][0]["evidence_variant_id"] == variant_id
    assert public["display_records"][0]["record_number"] == 1
    assert public["classification"]["primary_category"] == "sigs"
    assert public["classification"]["is_irrelevant"] is False


def test_extract_with_injected_reply_produces_rows_and_mixed_column() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pdf = str(Path(tmp) / "paper.pdf")
        _make_pdf(pdf)

        def fake_extractor(messages):
            return {
                "records": [{
                    "target_pest": "Tuta absoluta",
                    "target_gene": "RyR",
                    "duration": "72 h",
                    "relative_mrna_level": "45%",
                    "positions": {"target_pest": "p1 s1", "target_gene": "p1 s1",
                                  "duration": "p1 s2", "relative_mrna_level": "p1 s2"},
                    "mixed": "62% (mortality) @ p1 s2 missing: dosage",
                }],
                "unattached": [],
            }

        result = extract(pdf, ExtractionOptions(max_pages=5, with_images=False,
                                                extractor=fake_extractor))
        assert result["summary"]["rows"] == 1
        assert result["summary"]["rows_with_mixed"] == 1
        assert "Mixed" in result["display_columns"]
        row = result["display_records"][0]
        assert row["record"]["Target Gene"] == "RyR"
        assert row["mixed"].startswith("62%")


def test_document_checks_flag_fields_the_paper_reports_but_output_leaves_empty() -> None:
    texts = {1: "dsRNA template (300-500 bp). Three weeks after infiltration. "
                "doi: 10.3389/fphys.2020.00123"}
    rows = [{"record": {"Category": "sigs"}}]
    flagged = {(item["field"], item["reason"]) for item in document_checks(texts, rows)}
    assert ("rna_length", "length_reported_but_empty") in flagged
    assert ("notes", "setup_interval_not_recorded") in flagged
    assert ("reference", "reference_reported_but_empty") in flagged


def test_document_checks_accept_filled_fields() -> None:
    texts = {1: "doi: 10.3389/fphys.2020.00123"}
    rows = [{"record": {"Reference": "Tzin et al., 2015"}}]
    assert document_checks(texts, rows) == []


def test_dosage_holding_two_preparations_is_flagged() -> None:
    rows = [{"record": {"Dosage": "400 ng/µl sucrose diet, 400 ng/µl sucrose diet "
                                  "(dsSNF7) + 400 ng/µl sucrose diet (dsdsRNase)"}}]
    assert dosage_mixes_preparations(rows) == [0]
    assert rows[0]["issues"][0]["reason"] == "dosage_mixes_preparations"


def test_dosage_with_several_amounts_of_one_preparation_is_fine() -> None:
    rows = [{"record": {"Dosage": "200 ng/µl sucrose diet, 400 ng/µl sucrose diet"}},
            {"record": {"Dosage": "40 µg dsRNA conjugated with CQD, "
                                  "80 µg dsRNA conjugated with CQD"}}]
    assert dosage_mixes_preparations(rows) == []


def test_dosage_with_one_entry_is_fine() -> None:
    rows = [{"record": {"Dosage": "400 ng/µl sucrose diet (dsSNF7) + dsdsRNase"}}]
    assert dosage_mixes_preparations(rows) == []
