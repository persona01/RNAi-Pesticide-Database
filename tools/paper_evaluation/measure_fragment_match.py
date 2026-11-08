"""How much of each cited fragment actually appears on the page?

Shows the longest run of consecutive words shared by the fragment and the page,
for positions that currently fail and for a control sample that pass.
"""
import collections
import json
import re

import fitz

PAPERS = (8, 10)
RUN = "paper_extraction_no_think"


def norm_words(text: str) -> list[str]:
    text = (text or "").replace("\u00ad", "").replace("\u00b5", "\u03bc").casefold()
    text = re.sub(r"[\-\u2010-\u2015]", "", text)
    text = re.sub(r"[^0-9a-z\u03bc%.,;:()/ ]", " ", text)
    return [w for w in re.split(r"\s+", text) if w]


def longest_run(fragment: str, page: str) -> int:
    a, b = norm_words(fragment), norm_words(page)
    if not a or not b:
        return 0
    best = 0
    # dynamic programming on word sequences
    prev = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best


def fragments(position_text: str) -> list[str]:
    out = []
    for chunk in str(position_text or "").split(";"):
        for label in re.findall(r"「([^」]*)」", chunk):
            out.append(label)
    return out


def main() -> None:
    buckets = collections.Counter()
    details = []
    control = []
    for paper in PAPERS:
        data = json.load(open(f"output/{RUN}/{paper}.json", encoding="utf-8"))
        doc = fitz.open(f"data/fixtures/ai_reader/{paper}.pdf")
        pages = {index + 1: doc[index].get_text("text") for index in range(len(doc))}
        for record in data["records"]:
            for issue in record["issues"]:
                if issue["reason"] != "label_not_on_page":
                    continue
                field = issue["field"]
                position_text = record["positions"].get(field, "")
                page_number = int(re.match(r"^p(\d+)", position_text).group(1))
                page = pages.get(page_number, "")
                for fragment in fragments(position_text):
                    run = longest_run(fragment, page)
                    buckets["1-4" if run < 5 else "5-9" if run < 10 else "10+"] += 1
                    details.append((paper, field, run, fragment[:70]))
            for field, position_text in record["positions"].items():
                page_number = int(re.match(r"^p(\d+)", position_text).group(1))
                for fragment in fragments(position_text):
                    control.append(longest_run(fragment, pages.get(page_number, "")))

    print("failed label positions by longest matching run:")
    for key in ("1-4", "5-9", "10+"):
        print(f"  {key}: {buckets[key]}")
    print("control (all cited fragments):", collections.Counter(
        "1-4" if r < 5 else "5-9" if r < 10 else "10+" for r in control))
    print("\nif the rule were 'at least 5 words match', these would pass:")
    for item in details:
        if item[2] >= 5:
            print("  paper", item[0], item[1], "run", item[2], "|", item[3])


if __name__ == "__main__":
    main()
