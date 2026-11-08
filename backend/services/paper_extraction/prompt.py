"""Prompt and output contract for the new extraction path.

The contract is deliberately narrow: every value must carry a position, values
whose conditions cannot be determined go into ``mixed``, and values that cannot
be attached to any record go into ``unattached``.
"""

from __future__ import annotations

PROMPT_VERSION = "paper-extraction-prompt-v7"

FIELD_LIST = """{field_list}

"category" is decided by how the pest finally meets the RNA and must be one of:
sigs (RNA applied directly: injection, immersion, spray, plant uptake, diet),
higs (pest eats RNA-expressing plant tissue), migs (a live microbe carries the RNA),
vigs (an infectious virus carries the RNA), others.
"gene_type" is the process category the paper puts the gene in, using the paper's
own wording: Immunology, Stress response, Metabolism, Transporter, Cuticle,
Reproduction, Cellular function, and so on. It is a label, not a sentence.
"gene_function" is one sentence about what the gene product does, written from the
paper's description, for example "IAP inhibits apoptosis". Never put the process
category there; leave it empty when the paper does not describe the gene.
"pest_developmental_stage" must be one of: Egg, Larva/Nymph, Pupa, Adult.
"rna_type" must be one of: dsRNA, siRNA, hpRNA, miRNA."""

POSITION_RULES = """Every field value except "category" must have a position entry in that record's
"positions" object, keyed by the same field name. A position is one of:
  p<page> 「<row label>」「<column header>」        for a value read from a table cell
  p<page> 「<sentence fragment copied verbatim>」  for a value read from running text
For running text, the fragment must contain the value itself and must be copied
character for character from the page; do not paraphrase, shorten with "...", or
merge two sentences. "category" is your classification of the treatment and needs
no position."""

MIXED_RULES = """A value whose conditions cannot be determined goes into that record's
"mixed" string instead of a normal field. One entry per value, entries separated
by " | ". Each entry has the form:
  <value><unit> (<endpoint>) @ p<page> 「<verbatim fragment or row label>」 missing: <field,field>
Example:
  45% (mortality) @ p6 「TaRy dsRNA-CS-TPP, 1750 ng/day」「72 h」 missing: duration
Never borrow a condition from another treatment to fill a gap."""

UNATTACHED_RULES = """A value that cannot be attached to any record (for example no target gene
and no target pest) goes into the top-level "unattached" array, using the same
entry text form as "mixed"."""

BODY_RULES = """You read one RNAi paper and return database records.

Rules:
1. One record per preparation. A preparation is what the pest actually receives:
   which RNA is in it, the carrier, the route, the dose and the exposure time. Two
   different preparations are two records even when they silence the same pest
   gene. Different amounts of the same preparation are not: list them in "dosage"
   separated by ", ". Duration is always a single value.
2. "target_gene" lists every RNA that preparation silences, including a helper RNA
   such as dsRNase that was added to improve RNAi. A treatment that adds a second
   dsRNA is a record whose target_gene names both, not the same record as the
   single-dsRNA treatment, and not a note on one record.
3. A condition usually has more than one measured outcome. Record every outcome
   the paper reports for that condition, not only the strongest one: mortality,
   weight or growth, reproduction, osmotic pressure, virus titer and
   transmission, target-gene expression. Put each outcome in the record's
   "outcomes" array as {field, label, text, position}, where field is
   "phenotypic_result" or "relative_mrna_level" and label names the endpoint.
   Keep each reported number in that outcome's text, and keep the comparison basis
   in it when the paper states one ("62% mortality relative to the GFP control").
   Do not repeat the treatment conditions in the outcome text: the record itself
   is that treatment.
4. "phenotype" holds short labels only (for example "Lethality,Growth Inhibition"),
   comma separated. The measured statements go in the outcomes, not there.
5. When the paper states the dsRNA or construct length, fill "rna_length".
6. "duration" is the time the pest was exposed. A setup interval (for example
   weeks between infiltration and the bioassay) belongs in "notes", not here.
7. Read tables and figures as well as running text. Only report a number you can
   read; never estimate from a chart axis or interpolate.
8. Never move a value or a condition from one treatment to another. A combined
   treatment's result must not be copied to a single-gene record.
9. Do not invent fields, do not translate the paper, do not output explanations.
10. Return one JSON object and nothing else."""

OUTPUT_SHAPE = """Output JSON shape. Every field below is shown once, including the ones that are
easy to forget (category, gene_type, rna_length, reference, notes):
{
  "records": [
    {
      "category": "higs",
      "target_pest": "...", "pest_order": "Hemiptera",
      "pest_developmental_stage": "Adult", "target_gene": "...",
      "gene_type": "Immunology", "gene_function": "...",
      "rna_type": "dsRNA", "rna_production_method": "...", "rna_sequence": "...",
      "rna_length": "300-500 bp",
      "delivery_material": "...", "feeding_material": "...", "dosage": "...",
      "application_method": "...", "experimental_environment": "...",
      "duration": "...", "transgenic_plant": "...", "vector": "...",
      "phenotype": "Lethality", "reference": "...", "notes": "...",
      "positions": {"target_gene": "p2 「...」", "duration": "p6 「...」「...」"},
      "outcomes": [
        {"field": "phenotypic_result", "label": "mortality",
         "text": "62% after 10 days relative to the GFP control",
         "position": "p6 「...」「...」"},
        {"field": "relative_mrna_level", "label": "knockdown",
         "text": "reduced to 38% of control",
         "position": "p7 「...」"}
      ],
      "mixed": "45% (mortality) @ p6 「...」「...」 missing: duration"
    }
  ],
  "unattached": ["45% (mortality) @ p9 s12 missing: target_gene,target_pest"]
}
Only include a category-specific field when the record's category has it. Fill
"reference" with the paper's own citation (authors and year, or the DOI as printed)
and "notes" with anything that qualifies the record but has no column of its own."""


def system_prompt() -> str:
    from .fields import prompt_field_list

    return "\n\n".join([
        f"Paper extraction policy ({PROMPT_VERSION}).",
        BODY_RULES,
        FIELD_LIST.format(field_list=prompt_field_list()),
        POSITION_RULES,
        MIXED_RULES,
        UNATTACHED_RULES,
        OUTPUT_SHAPE,
    ])


def user_instruction(document_meta: dict) -> str:
    """Short instruction placed before the page text; keeps page markers findable."""
    return (
        "Extract database records from the pages below. "
        f"The body runs from page {document_meta['first_page']} to page "
        f"{document_meta['last_page']}. "
        "Page text is marked as --- Page N --- and each page is followed by its image "
        "as [image of page N]. Return only the JSON object."
    )
