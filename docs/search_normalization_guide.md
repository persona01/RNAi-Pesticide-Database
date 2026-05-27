# Search Normalization Guide

This document describes the current normalization rules used by the regular search flow in the RNAi database application.

The goal is simple: users should be able to search with the text they see on the page, even when the stored data contains markup, special punctuation, or spacing differences.

## Where normalization is applied

Normalization is now applied in both backend and frontend search paths:

- Backend query generation: `backend/search_text.py`
- Backend SQL search clauses: `backend/sql_utils.py`
- Backend fuzzy search cache and reference display normalization: `backend/database.py`
- Frontend table-page matching: `src/components/Search/searchText.ts`
- Frontend row filtering: `src/components/Search/queryMatcher.ts`

The homepage search uses the same backend search endpoint, so it follows the same normalization rules.

## What is normalized

The current normalization pipeline removes or standardizes the following:

1. Unicode compatibility forms
   - Text is normalized with `NFKC`
   - This reduces differences between visually similar characters with different encodings

2. HTML and XML tags
   - Example: `<scp>miRNA</scp>` becomes `miRNA`
   - Example: `<i>Aphidoidea</i>` becomes `Aphidoidea`

3. HTML entities
   - Example: `&alpha;` is unescaped before matching

4. Unicode hyphen variants
   - Characters such as `‐`, `‑`, `–`, `—`, and `−` are normalized to a regular hyphen

5. Punctuation and special symbols
   - Most non-letter, non-digit, non-space characters are removed for matching
   - This makes parentheses, commas, slashes, and similar punctuation less important for search

6. Extra whitespace
   - Multiple spaces, tabs, and newlines are collapsed into a single space

7. Case differences
   - Matching is case-insensitive

## Example

The following title:

```text
Plant-derived artificial miRNA effectively reduced the proliferation of aphid (Aphidoidea) through spray-induced gene silencing
```

is treated as the same search text as stored variants such as:

```text
Plant‐derived artificial <scp>miRNA</scp> effectively reduced the proliferation of aphid (<i>Aphidoidea</i>) through spray‐induced gene silencing
```

This is why a user can search with the plain title they copied from an article and still find the record.

## Search flow

The regular search flow works in three steps:

1. The user enters a query in the search box.
2. The query is normalized before it is sent to the backend.
3. The backend normalizes the database field values again before applying `LIKE` matching.

For table pages, the current page of rows is also filtered again on the frontend using the same normalization logic.

## Fields covered

The normalization is applied to the fields used by the regular search flow, including:

- `Target Pest`
- `Pest Order`
- `Target Gene`
- `Gene Type`
- `PMID`
- `Reference`

The `Reference` field needs special care because published article titles often contain tags and formatting artifacts. The backend also normalizes `Reference` for API output so the UI shows clean text.

## What this does not change

Normalization does not:

- infer synonyms beyond the cleaned text
- split search terms into a full semantic search engine
- search across tables that are not part of the query path
- replace the existing filter logic for dropdown facet filters

This is still substring-based matching after cleanup, not a full document ranking system.

## Practical guidance

- Search with the visible title text first.
- Do not worry about tag markup such as `<scp>` or `<i>`.
- Do not worry about line breaks copied from PDFs or web pages.
- If the title still does not match, check whether the record is actually stored in the expected table and whether the field being searched is locked to a single column.

## Related files

- [`backend/search_text.py`](../backend/search_text.py)
- [`backend/sql_utils.py`](../backend/sql_utils.py)
- [`backend/database.py`](../backend/database.py)
- [`src/components/Search/searchText.ts`](../src/components/Search/searchText.ts)
- [`src/components/Search/queryMatcher.ts`](../src/components/Search/queryMatcher.ts)

