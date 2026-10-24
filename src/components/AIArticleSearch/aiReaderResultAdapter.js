export function getAIReaderDisplayModel(result) {
  if (result?.schema_version !== 'ai-reader-result') {
    throw new Error('Unsupported AI Reader result schema')
  }
  if (!Array.isArray(result.display_columns) || !Array.isArray(result.display_records)) {
    throw new Error('Invalid AI Reader display contract')
  }
  return {
    columns: [...result.display_columns],
    rows: result.display_records.map((projection) => ({
      ...(projection?.record && typeof projection.record === 'object' ? projection.record : {}),
      projection_id: projection?.projection_id || '',
      entry_id: projection?.entry_id || '',
      evidence_variant_id: projection?.evidence_variant_id || '',
      ...(projection?.display_label ? { display_label: projection.display_label } : {}),
      validation_status: projection?.validation_status || '',
      review_flags: Array.isArray(projection?.review_flags) ? [...projection.review_flags] : [],
    })),
    classification: {
      isIrrelevant: Boolean(result.classification?.is_irrelevant),
      primaryCategory: result.classification?.primary_category || '',
      reasoning: result.classification?.reasoning || '',
    },
  }
}
