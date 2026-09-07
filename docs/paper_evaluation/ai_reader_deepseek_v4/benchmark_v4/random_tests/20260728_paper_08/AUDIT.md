# AI Reader V4 random test — paper 08 audit

## Status

- Test role: retrospective random test.
- Selection: paper 8 from candidates 2–10 using system cryptographic randomness.
- Gold inventory: 54 source semantic facts, written from the original paper and frozen before prediction.
- Current `V4-r1` revision: 50 headline-scored facts and 4
  standard-excluded source facts.
- Model: `deepseek-v4-flash`.
- Run: one successful `single_pass` run.
- Judgment: deterministic V4 audit; no independent GPT judgment.

Paper 8 appears in the historical development-paper list, so this result is
not an unseen holdout result and must not be used as evidence against V4
overfitting.

## Headline counts

| Disposition | Count |
|---|---:|
| TP | 48 |
| FP unsupported | 19 |
| FN | 2 |
| Standard-excluded source facts | 4 |
| Ambiguous | 0 |
| Not judged | 0 |

The 19 FP values are unique semantic assertions, not raw field occurrences.
Repeated `dsRNA` values are counted once per pest owner. A compound field is
split only where it asserts genuinely different outcomes for the same
treatment owner.

## Missing Gold facts

| Gold ID | Missing information | Failure pattern |
|---|---|---|
| `p08_g027` | bioassay began three weeks after plant infiltration | pre-exposure timing omitted |
| `p08_g028` | aphids exposed from birth to day 7 | exposure duration replaced by the later 8-day reproduction interval |

## Standard-excluded source facts

| Gold ID | Source information | Revised V4 treatment |
|---|---|---|
| `p08_g021` | 250–500 bp coding-region target inserts | optional cloning metadata; no FN |
| `p08_g022` | five fused 250 bp psyllid ST inserts | optional construct architecture; no FN |
| `p08_g045` | complete day-4 psyllid treatment matrix | exhaustive matrix coverage optional; contradictory predictions can still be FP |
| `p08_g046` | psyllid egg production did not differ among treatments | secondary unchanged phenotype; no FN |

## Unsupported-fact groups

| Group | Count | Main issue |
|---|---:|---|
| exact `dsRNA` molecular type | 2 | plant-expressed RNAi was supported, but the exact produced molecule was not stated |
| aphid transcript result | 5 | invented pairwise values, wrong MpST4-only effect, and unsupported exact triple values |
| aphid osmotic result | 3 | pairwise treatments were assigned an endpoint not reported for those owners |
| aphid fecundity result | 4 | pairwise and triple treatments were assigned an endpoint reported only for single-gene owners |
| psyllid osmotic result | 2 | day-4 effects were overgeneralized as no effect across the assay |
| psyllid mortality result | 3 | AQP mortality was propagated to SUC, five-ST, and all-target owners |

## Chain diagnosis

The dominant error is owner and time binding, not simple entity recognition.
The system finds the pests, genes, delivery route, and broad phenotypes well,
but it expands a paper-level finding into treatment rows that were not
measured for that endpoint. The second issue is unsupported quantitative
completion: it supplies approximate transcript reductions where the paper
does not report those treatment-specific values. The two remaining FNs both
show failure to preserve biologically distinct timing stages.

This test does not indicate that V4 itself is overfitted or generalizes well:
paper 8 was already part of the historical development set. A defensible
generalization claim requires a newly frozen, unseen multi-paper holdout.

The four scope exclusions were adopted after this prediction was reviewed.
The revised score is therefore a transparent post-hoc standard correction,
not a newly frozen benchmark result.

The revision is locked by a separate manifest that records the parent freeze
hash, revised standard/policy/evaluator hashes, and the four excluded Gold
IDs. The original 54-fact Gold and frozen prediction files were not rewritten.
