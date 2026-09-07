from backend.services.ai_reader_pipeline.windowing import (
    build_budgeted_windows,
    prepare_extraction_pages,
)


def test_prepare_extraction_pages_keeps_text_before_mid_page_acknowledgements() -> None:
    pages = [
        {
            "page_num": 9,
            "content": (
                "Final experimental result.\n\n"
                "Acknowledgements\n\n"
                "We thank the laboratory staff."
            ),
        },
        {"page_num": 10, "content": "References\n\n[1] Example citation."},
    ]

    kept_pages, exclusions = prepare_extraction_pages(pages)

    assert kept_pages == [{"page_num": 9, "content": "Final experimental result."}]
    assert [(item["page_num"], item["reason"], item["excluded_text"]) for item in exclusions] == [
        (9, "acknowledgements", "Acknowledgements\n\nWe thank the laboratory staff."),
        (10, "references", "References\n\n[1] Example citation."),
    ]
    assert exclusions[0]["source_char_start"] == pages[0]["content"].index("Acknowledgements")
    assert exclusions[0]["source_char_end"] == len(pages[0]["content"])
    assert exclusions[1]["source_char_start"] == 0
    assert exclusions[1]["source_char_end"] == len(pages[1]["content"])


def test_prepare_extraction_pages_resumes_after_acknowledgements_section() -> None:
    pages = [{
        "page_num": 3,
        "content": (
            "Results\n\nMortality reached 60%.\n\n"
            "Acknowledgments\n\nThanks to the team.\n\n"
            "Data availability\n\nData are in the repository."
        ),
    }]

    kept_pages, exclusions = prepare_extraction_pages(pages)

    assert kept_pages[0]["content"] == (
        "Results\n\nMortality reached 60%.\n\n"
        "Data availability\n\nData are in the repository."
    )
    assert exclusions[0]["excluded_text"] == "Acknowledgments\n\nThanks to the team."


def test_prepare_extraction_pages_detects_single_newline_section_heading() -> None:
    pages = [{
        "page_num": 7,
        "content": (
            "Conclusion\nMortality reached 60%.\n"
            "Acknowledgements\nWe thank the laboratory.\n"
            "References\n[1] Example citation."
        ),
    }]

    kept_pages, exclusions = prepare_extraction_pages(pages)

    assert kept_pages[0]["content"] == "Conclusion\nMortality reached 60%."
    assert [(item["reason"], item["source_char_start"]) for item in exclusions] == [
        ("acknowledgements", pages[0]["content"].index("Acknowledgements")),
        ("references", pages[0]["content"].index("References")),
    ]
    assert exclusions[-1]["source_char_end"] == len(pages[0]["content"])


def test_budgeted_windows_split_oversized_text_without_losing_characters() -> None:
    content = "A" * 120

    windows = build_budgeted_windows(
        [{"page_num": 1, "content": content}],
        max_tokens=40,
        overlap_tokens=0,
        token_counter=len,
    )

    assert len(windows) > 1
    assert all(window["estimated_tokens"] <= 40 for window in windows)
    spans = [span for window in windows for span in window["source_spans"]]
    assert spans[0]["source_char_start"] == 0
    assert spans[-1]["source_char_end"] == len(content)
    assert all(
        left["source_char_end"] == right["source_char_start"]
        for left, right in zip(spans, spans[1:])
    )
    assert "".join(content[span["source_char_start"]:span["source_char_end"]] for span in spans) == content


def test_budgeted_windows_add_bounded_overlap_and_keep_continuous_novel_coverage() -> None:
    content = "ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 4

    windows = build_budgeted_windows(
        [{"page_num": 2, "content": content}],
        max_tokens=40,
        overlap_tokens=8,
        token_counter=len,
    )

    assert all(window["estimated_tokens"] <= 40 for window in windows)
    assert all(window["overlap_source_spans"] for window in windows[1:])
    novel_spans = [
        span
        for window in windows
        for span in window["source_spans"][len(window["overlap_source_spans"]):]
    ]
    assert novel_spans[0]["source_char_start"] == 0
    assert novel_spans[-1]["source_char_end"] == len(content)
    assert all(
        left["source_char_end"] == right["source_char_start"]
        for left, right in zip(novel_spans, novel_spans[1:])
    )
    for previous, current in zip(windows, windows[1:]):
        overlap = current["overlap_source_spans"]
        overlap_text = "".join(
            content[span["source_char_start"]:span["source_char_end"]]
            for span in overlap
        )
        previous_novel = previous["source_spans"][len(previous["overlap_source_spans"]):]
        previous_text = "".join(
            content[span["source_char_start"]:span["source_char_end"]]
            for span in previous_novel
        )
        assert previous_text.endswith(overlap_text)
        assert len(overlap_text) <= 8


def test_budgeted_windows_prefer_paragraph_boundaries_before_character_fallback() -> None:
    content = "A" * 10 + "\n\n" + "B" * 10 + "\n\n" + "C" * 10

    windows = build_budgeted_windows(
        [{"page_num": 4, "content": content}],
        max_tokens=30,
        overlap_tokens=0,
        token_counter=len,
    )

    assert windows[0]["source_spans"][-1]["source_char_end"] == content.index("B")
