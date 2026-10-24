# Real-paper Reader replay provenance

`real_submission.input.json` is a real historical Reader output, not manually
invented extraction data. Its filename describes the intended submission replay;
it is **not** an export of a successfully persisted production submission.

- Source artifact: `docs/paper_evaluation/ai_reader_deepseek_v4/full10_real_llm_v4r2_20260728/runs/single_pass/paper_02.json`.
- Source artifact SHA-256: `ba50d819e6844d0b52b3bb3f0e71c90f635e8e0dffe5f7e0fec4ab05948d3823`.
- Original paper DOI: `10.3390/ijms23063267`.
- Original PDF: `data/fixtures/ai_reader/2.pdf`.
- PDF SHA-256: `d90dfa5dc3ac740b4ac84f7a38e1fc614ffc2225ada7901a3460fe1fc8ab89e8` (recomputed and verified locally).
- Historical Reader model: `deepseek-v4-flash`.
- Historical run started: `2026-07-28T14:14:07.560081+00:00`; status: `success`.
- Historical code revision: `6b078ebb3f8804dc880f93cfebfacbd166b988ca`.
- Original internal schema: `ai-reader-entry-evidence-v4`.
- Exported fixture SHA-256: `c019a8f847b13dbbd830e50a3d6af58391ff4f42cffd00c68240649f9c4da568`.

## Transformations and interpretation

Only the historical schema label was normalized to
`ai-reader-entry-evidence`; private diagnostics were omitted and replaced with an
empty object. Entry, variant and projection objects, original IDs, version fields,
source pages, owner quotes, validation status and review flags remain unchanged.
The source artifact's public display records were checked against its internal
projection records and match exactly. A test may assign a local positive
`submission_id` to replay the fixture; that ID must never be described as an
existing production submission ID.

There are 2 entries, 2 evidence variants and 2 projections (ISWI and BRM in
Tuta absoluta). RNA sequences were not reported, so the entry identifiers remain
provisional. The historical source page arrays cover pages 1-10; they identify an
extraction window and do not prove exact field-level page attribution. Both
owner quotes have `quote_status = unverified`. A compiler must preserve the
review status and must not upgrade these sources to verified precise locators.
This fixture freezes Reader behavior; it does not certify biological truth.

## Production submission availability

A read-only inspection of the configured PostgreSQL database on 2026-09-07 found
no `downstream_reference_entries` rows. All 3 existing submission rows were failed
and had no result JSON. No business data was written or modified. Accordingly,
the stronger acceptance criterion of replaying an existing successful production
submission still requires such a submission to become available. This real-paper
fixture provides reproducible compiler coverage in the meantime.
