"""Of the values that fail `value_not_on_page`, how many are absent from the whole text layer?

A value read from a figure may legitimately be missing from the PDF text, because
the page image carries it. Those cases must be separated from wrong-page cites.
"""
import json
import re

import fitz

RUN = "paper_extraction_no_think"
PAPERS = (8, 10)


def numbers(text: str) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", text or "")


def norm(text: str) -> str:
    text = (text or "").replace("\u00ad", "").replace("\u00b5", "\u03bc").casefold()
    text = re.sub(r"[\-\u2010-\u2015]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def probe(value: str) -> str:
    """A short needle from the value: its first number, else its first four words."""
    nums = numbers(value)
    if nums:
        return nums[0]
    words = norm(value).split()
    return " ".join(words[:4]) if len(words) >= 2 else ""


def main() -> None:
    total = absent_everywhere = present_elsewhere = 0
    samples = []
    for paper in PAPERS:
        data = json.load(open(f"output/{RUN}/{paper}.json", encoding="utf-8"))
        doc = fitz.open(f"data/fixtures/ai_reader/{paper}.pdf")
        pages = {i + 1: doc[i].get_text("text") for i in range(len(doc))}
        whole = norm(" ".join(pages.values()))
        for record in data["records"]:
            for issue in record["issues"]:
                if issue["reason"] != "value_not_on_page":
                    continue
                total += 1
                field = issue["field"]
                value = record["fields"].get(field, "")
                needle = probe(value)
                if not needle:
                    absent_everywhere += 1
                    continue
                if needle in whole:
                    present_elsewhere += 1
                    if len(samples) < 10:
                        samples.append((paper, field, value[:60], "found in text layer"))
                else:
                    absent_everywhere += 1
                    if len(samples) < 10:
                        samples.append((paper, field, value[:60], "absent from text layer"))
    print("value_not_on_page failures:", total)
    print("  needle absent from the whole text layer:", absent_everywhere)
    print("  needle present somewhere in the text:", present_elsewhere)
    print("\nsamples:")
    for item in samples:
        print("  ", item)


if __name__ == "__main__":
    main()
