/** Selected workbench text that rides above the question field as removable chips. */
export const QUESTION_LIMIT = 8000
export const SELECTION_EMPTY_MESSAGE = 'Select the text you want to add first.'
export const SELECTION_DUPLICATE_MESSAGE = 'That text is already attached.'
export const SELECTION_TOO_LONG_MESSAGE = 'The attached excerpts cannot exceed 8000 characters.'

/** A selection counts only when it has non-whitespace characters. */
export function usableSelection(text) {
  return typeof text === 'string' && text.trim() ? text : ''
}

/** The live selection wins; the buffered one survives a click that cleared it. */
export function pickSelection(current, buffered) {
  return usableSelection(current) || usableSelection(buffered)
}

/** Append one selection to the attached excerpts, unchanged. */
export function attachSelection(selection, chunks = [], limit = QUESTION_LIMIT) {
  const list = Array.isArray(chunks) ? chunks : []
  const text = usableSelection(selection)
  if (!text) return { ok: false, reason: 'empty', chunks: list }
  if (list.some((item) => item.text === text)) return { ok: false, reason: 'duplicate', chunks: list }
  const used = list.reduce((total, item) => total + item.text.length, 0)
  if (used + text.length > limit) return { ok: false, reason: 'too-long', chunks: list }
  return { ok: true, chunks: [...list, { text }] }
}

export function selectionMessage(reason) {
  if (reason === 'duplicate') return SELECTION_DUPLICATE_MESSAGE
  if (reason === 'too-long') return SELECTION_TOO_LONG_MESSAGE
  return SELECTION_EMPTY_MESSAGE
}

/** One chip line: whitespace collapsed for display only, never for the payload. */
export function snippetPreview(text, max = 80) {
  const flat = String(text ?? '').replace(/\s+/g, ' ').trim()
  return flat.length > max ? `${flat.slice(0, max)}…` : flat
}

/** The question body plus every attached excerpt, verbatim, separated by a blank line. */
export function questionWithSelection(question, chunks = []) {
  const body = typeof question === 'string' ? question.trim() : ''
  const excerpts = (Array.isArray(chunks) ? chunks : []).map((item) => usableSelection(item.text)).filter(Boolean)
  return [body, ...excerpts].filter(Boolean).join('\n\n')
}
