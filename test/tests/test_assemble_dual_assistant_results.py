import json

import pytest

from tools.paper_evaluation.assemble_dual_assistant_results import (
    apply_technical_retries,
    assemble_set,
    main,
    merge_completed_set,
)


def _run(case_id, question, payload=None):
    return {"results": [{"id": case_id, "question": question, "terminal_payload": payload or {}}]}


def test_exact_initial_question_is_reused_with_full_terminal_payload():
    terminal = {"kind": "answer", "content": "ok", "data_results": [{"rows": [{"id": 1}]}]}
    benchmark = {"cases": [{"id": "V16-X", "question": "Question?", "result_origin": "initial_official_run"}]}
    result = assemble_set(
        benchmark,
        {"cases": [{"id": "V16-X", "question": "Question?"}]},
        _run("V16-X", "Question?", terminal),
        _run("V16-X", "Question?", {"kind": "answer", "content": "baseline"}),
    )
    assert result["reused_v16"]["results"][0]["terminal_payload"] == terminal
    assert result["incremental"]["case_count"] == 0


def test_rewritten_question_cannot_reuse_old_output():
    benchmark = {"cases": [{"id": "V16-X", "question": "Changed?", "result_origin": "initial_official_run"}]}
    with pytest.raises(ValueError, match="unsafe reuse"):
        assemble_set(
            benchmark,
            {"cases": [{"id": "V16-X", "question": "Original?"}]},
            _run("V16-X", "Original?"),
            _run("V16-X", "Original?"),
        )


def test_new_case_is_incremental_only():
    benchmark = {"cases": [{"id": "V16-N", "group": "g", "question": "New?", "result_origin": "new_run"}]}
    result = assemble_set(benchmark, {"cases": []}, {"results": []}, {"results": []})
    assert result["incremental"]["cases"][0]["id"] == "V16-N"


def test_completed_outputs_merge_in_benchmark_order():
    benchmark = {"cases": [
        {"id": "V16-A", "question": "A?"},
        {"id": "V16-B", "question": "B?"},
    ]}
    combined_v16, combined_no_tool, missing = merge_completed_set(
        benchmark,
        _run("V16-A", "A?", {"data_results": [{"row_count": 2}]}),
        _run("V16-A", "A?"),
        _run("V16-B", "B?"),
        _run("V16-B", "B?")["results"],
    )
    assert [item["id"] for item in combined_v16["results"]] == ["V16-A", "V16-B"]
    assert [item["id"] for item in combined_no_tool] == ["V16-A", "V16-B"]
    assert combined_v16["results"][0]["terminal_payload"]["data_results"][0]["row_count"] == 2
    assert missing == []


def test_only_successful_http_429_retry_can_replace_formal_result():
    question = "Retry me?"
    original = {"results": [{
        "id": "V16-R", "question": question, "ok": False,
        "error": {"type": "HTTPError", "message": "429 Client Error"},
    }]}
    retry = {"results": [{
        "id": "V16-R", "question": question, "ok": True,
        "error": None, "terminal_payload": {"kind": "answer", "content": "done"},
    }]}
    overlaid, audit = apply_technical_retries(original, retry)
    assert overlaid["results"][0]["terminal_payload"]["content"] == "done"
    assert audit[0]["original_result"]["error"]["type"] == "HTTPError"


def test_non_429_failure_cannot_be_hidden_by_retry():
    original = {"results": [{
        "id": "V16-R", "question": "Q?", "ok": False,
        "error": {"type": "RouteError", "message": "planner failed"},
    }]}
    retry = {"results": [{"id": "V16-R", "question": "Q?", "ok": True, "error": None}]}
    with pytest.raises(ValueError, match="not an original HTTP 429"):
        apply_technical_retries(original, retry)


def test_main_uses_current_source_v16_run_not_legacy_docker_run(tmp_path, monkeypatch):
    dual_dir = tmp_path / "dual"
    initial = tmp_path / "initial"
    initial.mkdir()
    (initial / "benchmark_50.json").write_text(json.dumps({"cases": []}), encoding="utf-8")
    (initial / "v16_official_run_final.json").write_text(json.dumps({"results": []}), encoding="utf-8")
    (initial / "no_tool_official_run_final.json").write_text(json.dumps([]), encoding="utf-8")
    monkeypatch.setattr("tools.paper_evaluation.assemble_dual_assistant_results.BASE", initial)

    for stem in ("natural_language", "diagnostic_challenge"):
        question = "Current-source answer?"
        benchmark = {"cases": [{
            "id": "NEW-1",
            "question": question,
            "benchmark_category": "single_entity_lookup",
            "benchmark_suite": stem,
            "result_origin": "new_run",
        }]}
        dual_dir.mkdir(exist_ok=True)
        (dual_dir / f"{stem}_50.json").write_text(json.dumps(benchmark), encoding="utf-8")
        set_dir = dual_dir / stem
        set_dir.mkdir()
        (set_dir / "incremental_current_v16_run.json").write_text(json.dumps({
            "results": [{"id": "NEW-1", "question": question, "answer": "current"}]
        }), encoding="utf-8")
        (set_dir / "incremental_v16_run.json").write_text(json.dumps({
            "results": [{"id": "NEW-1", "question": question, "answer": "stale"}]
        }), encoding="utf-8")
        (set_dir / "incremental_no_tool_run.json").write_text(json.dumps([{
            "id": "NEW-1", "question": question, "answer": "baseline"
        }]), encoding="utf-8")

    assert main(["--dual-dir", str(dual_dir)]) == 0
    for stem in ("natural_language", "diagnostic_challenge"):
        combined = json.loads((dual_dir / stem / "combined_v16.json").read_text(encoding="utf-8"))
        assert combined["results"][0]["answer"] == "current"
