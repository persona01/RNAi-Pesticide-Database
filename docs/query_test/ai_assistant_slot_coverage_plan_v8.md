# AI Assistant Slot Coverage Plan v8

This batch is designed to cover every database/search-schema field that the
assistant can bind during planning, plus two raw-data fields that exist in the
source CSVs but are not promoted into the current search schema.

## Design Goal

v8 is not a route-bias or perturbation set. It is a slot coverage set:

- every search-schema field appears at least once across the 50 cases
- the source-only fields `DOI` and `LC50` are also exercised
- the cases mix single-slot and compound-slot binding
- the suite checks that field-specific slots do not collapse into generic
  `Target Pest` or `Reference` style bindings

## Case Mix

- 38 single-slot-dominant probes
- 12 compound probes, each combining multiple slots in one query

## Field Coverage

### Base fields

- ID
- Target Pest
- Pest Order
- Pest Developmental Stage
- Pest Taxonomy ID
- Target Gene
- Gene Type
- Gene Function
- RNA Type
- RNA Production Method
- RNA Pesticide sequence
- mRNA Sequence
- MFE Secondary Structure
- Centroid Secondary Structure
- RNA Length
- GC Content
- Knockdown Efficiency
- Phenotype
- Phenotypic Result
- RNAi Efficiency on Phenotype
- Reference
- DOI
- Notes
- Experimental Environment
- Application Method
- Duration
- Accession
- Relative mRNA Level

### SIGS-specific fields

- Delivery Material
- Feeding Material
- Dosage
- LC50

### HIGS-specific fields

- Transgenic Plant
- Plant Taxonomy ID
- `Transgenic  Site`
- Transformation Method
- Expression System
- Vector

### MIGS-specific fields

- Microbe
- Microbe Taxonomy ID
- Microbe Category
- Vector
- Yield
- Time Post-Application

### VIGS-specific fields

- Virus
- Virus Taxonomy ID
- Target mRNA Sequence
- GenBank/Accession
- Vector

### Source-only auxiliary fields

- DOI
- LC50

## Why this batch exists

The assistant has already been stressed on route stability and perturbation
handling. v8 shifts the focus to slot binding completeness:

- can the binder see every real field?
- do multi-slot queries keep all slots alive?
- do specific fields stay specific instead of collapsing into generic entity or
  value buckets?
- do missing or sparse fields such as DOI stay visible as coverage targets?
- do structure fields, taxonomy IDs, and accession-like identifiers survive
  slot binding instead of disappearing into generic text filters?

## Recording rule

If a case mismatches, do not patch code in this step. Record:

- case id
- actual route
- actual shape
- actual bound slots
- missing or collapsed fields
- which layer lost the field: routing, extraction, slot binding, scope, or shape

## Status

Run complete.

## Observed result

- Total: 50
- Passed: 0
- Failed: 50
- Clarification triggered: 0

## Correct reading of the result

The top-level `database_query` route is not a failure in v8. It is the expected
bucket for slot-coverage probes that are deliberately formulated as database
lookups.

What failed is the typed subplan after routing:

1. **Shape fidelity is weak**
   - 47/50 cases landed on `list`.
   - Only three multi-slot analytical cases reached `rank`, `distribution`, or
     `compare`.
   - This means the assistant is still flattening many field-specific lookups
     into the same generic list shape.

2. **Slot binding is incomplete**
   - 22 cases produced no useful slot binding at all.
   - 5 cases kept only one slot when the probe expected two or more.
   - The weakest fields are the sparse or auxiliary ones:
     `ID`, `Pest Taxonomy ID`, `Gene Type`, `Gene Function`,
     `RNA Production Method`, `MFE Secondary Structure`,
     `Centroid Secondary Structure`, `Plant Taxonomy ID`,
     `Microbe Taxonomy ID`, `Time Post-Application`,
     `Virus Taxonomy ID`, `Target mRNA Sequence`, and `GenBank/Accession`.

3. **Clarification did not fire**
   - This is not an over-clarification problem.
   - The chain is not reaching a state where it can safely ask about field
     ambiguity, because the slot recovery itself is too shallow.

## Interpretation

This v8 batch exposed a slot-coverage gap, not a routing gap.

The assistant is getting the request into the SQL family, but the field-level
typed plan is still uneven:

- common effect slots bind more reliably than sparse identifier slots
- some compound prompts survive into analytical shapes
- many field-level prompts still collapse into a generic lookup with missing
  slots

## Recording rule

When a mismatch appears, do not patch code in this step. Record:

- case id
- actual route
- actual shape
- actual bound slots
- missing or collapsed fields
- which layer lost the field: routing, extraction, slot binding, scope, or shape
