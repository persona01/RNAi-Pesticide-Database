export type SequenceMatchRange = { start: number; end: number } | null

export type SequenceSegment = {
  text: string
  matched: boolean
}

export const normalizeSequenceText = (value: unknown): string =>
  typeof value === 'string' ? value.toUpperCase() : ''

export const buildSequenceSegments = (
  sequence: unknown,
  matchRange: SequenceMatchRange,
  highlightAll = false
): SequenceSegment[] => {
  const text = normalizeSequenceText(sequence)
  if (!text) {
    return []
  }

  if (highlightAll) {
    return [{ text, matched: true }]
  }

  if (!matchRange || matchRange.start <= 0 || matchRange.end < matchRange.start) {
    return [{ text, matched: false }]
  }

  const startIndex = Math.max(0, matchRange.start - 1)
  const endIndex = Math.min(text.length, matchRange.end)

  if (startIndex >= text.length || endIndex <= 0 || startIndex >= endIndex) {
    return [{ text, matched: false }]
  }

  const segments: SequenceSegment[] = []

  if (startIndex > 0) {
    segments.push({ text: text.slice(0, startIndex), matched: false })
  }

  segments.push({ text: text.slice(startIndex, endIndex), matched: true })

  if (endIndex < text.length) {
    segments.push({ text: text.slice(endIndex), matched: false })
  }

  return segments
}
