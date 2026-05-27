const HTML_TAG_RE = /<[^>]+>/g
const HTML_ENTITY_RE = /&[a-z0-9#]+;/gi
const UNICODE_HYPHENS_RE = /[\u2010\u2011\u2012\u2013\u2014\u2212]/g
const NON_WORD_RE = /[^\p{L}\p{N}\s-]+/gu
const WHITESPACE_RE = /\s+/g

export const normalizeSearchText = (value: string) => {
  if (!value) return ''

  return value
    .normalize('NFKC')
    .replace(HTML_TAG_RE, ' ')
    .replace(HTML_ENTITY_RE, ' ')
    .replace(UNICODE_HYPHENS_RE, '-')
    .replace(/-+/g, ' ')
    .replace(NON_WORD_RE, ' ')
    .replace(WHITESPACE_RE, ' ')
    .trim()
}
