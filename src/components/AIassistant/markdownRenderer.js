const SAFE_LINK_PROTOCOLS = new Set(['http:', 'https:', 'mailto:'])

export const escapeHtml = (value) => {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

export const sanitizeHref = (href) => {
  const rawHref = String(href || '').trim()
  if (!rawHref) {
    return ''
  }

  try {
    const parsed = new URL(rawHref, 'https://example.com')
    return SAFE_LINK_PROTOCOLS.has(parsed.protocol) ? escapeHtml(rawHref) : ''
  } catch {
    return ''
  }
}

const renderInline = (value) => {
  let text = escapeHtml(value)
  text = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  text = text.replace(/\*(.+?)\*/g, '<em>$1</em>')
  text = text.replace(/`([^`]+)`/g, '<code>$1</code>')
  text = text.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_match, label, href) => {
    const safeHref = sanitizeHref(href)
    if (!safeHref) {
      return escapeHtml(label)
    }
    return `<a href="${safeHref}" target="_blank" rel="noopener noreferrer">${escapeHtml(label)}</a>`
  })
  return text
}

const splitTableRow = (line) => {
  const cells = []
  let current = ''
  let escaped = false

  for (const char of line) {
    if (escaped) {
      current += char
      escaped = false
      continue
    }
    if (char === '\\') {
      escaped = true
      continue
    }
    if (char === '|') {
      cells.push(current.trim())
      current = ''
      continue
    }
    current += char
  }

  cells.push(current.trim())

  if (cells.length && cells[0] === '') cells.shift()
  if (cells.length && cells[cells.length - 1] === '') cells.pop()
  return cells
}

const isTableSeparator = (line) => {
  return /^\s*\|?(\s*:?-{3,}:?\s*\|)+\s*$/.test(line)
}

const isUnorderedListLine = (line) => /^\s*[-*+]\s+/.test(line)
const isOrderedListLine = (line) => /^\s*\d+\.\s+/.test(line)
const isBlockquoteLine = (line) => /^\s*>\s?/.test(line)
const isHeadingLine = (line) => /^\s{0,3}#{1,6}\s+/.test(line)
const isHorizontalRule = (line) => /^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/.test(line)

const stripBlockquotePrefix = (line) => line.replace(/^\s*>\s?/, '')

const parseList = (lines, startIndex) => {
  const firstLine = lines[startIndex].trim()
  const ordered = isOrderedListLine(firstLine)
  const items = []
  let i = startIndex

  const itemPattern = ordered ? /^\s*\d+\.\s+/ : /^\s*[-*+]\s+/

  while (i < lines.length) {
    const line = lines[i].trim()
    if (!itemPattern.test(line)) break
    items.push(line.replace(itemPattern, '').trim())
    i += 1
  }

  const tag = ordered ? 'ol' : 'ul'
  return {
    html: `<${tag} class="markdown-list">${items.map((item) => `<li>${renderInline(item)}</li>`).join('')}</${tag}>`,
    nextIndex: i,
  }
}

const parseBlockquote = (lines, startIndex) => {
  const items = []
  let i = startIndex

  while (i < lines.length && isBlockquoteLine(lines[i])) {
    items.push(stripBlockquotePrefix(lines[i]).trim())
    i += 1
  }

  return {
    html: `<blockquote class="markdown-blockquote">${items.map((item) => `<p>${renderInline(item)}</p>`).join('')}</blockquote>`,
    nextIndex: i,
  }
}

export const renderMarkdown = (markdown) => {
  const lines = String(markdown || '').replace(/\r\n/g, '\n').split('\n')
  const chunks = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]
    const trimmed = line.trim()

    if (!trimmed) {
      i += 1
      continue
    }

    if (isHorizontalRule(trimmed)) {
      chunks.push('<hr class="markdown-rule" />')
      i += 1
      continue
    }

    const headingMatch = trimmed.match(/^(#{1,6})\s+(.+)$/)
    if (headingMatch) {
      const level = headingMatch[1].length
      const text = renderInline(headingMatch[2].trim())
      chunks.push(`<h${level} class="markdown-heading markdown-h${level}">${text}</h${level}>`)
      i += 1
      continue
    }

    if (trimmed.startsWith('```')) {
      const language = trimmed.slice(3).trim()
      const codeLines = []
      i += 1

      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i])
        i += 1
      }

      if (i < lines.length && lines[i].trim().startsWith('```')) {
        i += 1
      }

      const escapedCode = escapeHtml(codeLines.join('\n'))
      const languageBadge = language
        ? `<div class="markdown-code-language">${escapeHtml(language)}</div>`
        : ''
      chunks.push(`
        <div class="markdown-code-block">
          ${languageBadge}
          <pre><code>${escapedCode}</code></pre>
        </div>
      `)
      continue
    }

    if (isBlockquoteLine(trimmed)) {
      const parsed = parseBlockquote(lines, i)
      chunks.push(parsed.html)
      i = parsed.nextIndex
      continue
    }

    if ((isUnorderedListLine(trimmed) || isOrderedListLine(trimmed))) {
      const parsed = parseList(lines, i)
      chunks.push(parsed.html)
      i = parsed.nextIndex
      continue
    }

    if (trimmed.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const header = splitTableRow(trimmed)
      i += 2
      const rows = []
      while (i < lines.length && lines[i].trim().includes('|') && !isHeadingLine(lines[i].trim())) {
        const row = splitTableRow(lines[i].trim())
        if (row.length) rows.push(row)
        i += 1
      }

      const headHtml = header.map((cell) => `<th>${renderInline(cell)}</th>`).join('')
      const bodyHtml = rows
        .map((row) => `<tr>${header.map((_, idx) => `<td>${renderInline(row[idx] || '')}</td>`).join('')}</tr>`)
        .join('')

      chunks.push(`
        <div class="markdown-table-wrap">
          <table class="markdown-table">
            <thead><tr>${headHtml}</tr></thead>
            <tbody>${bodyHtml}</tbody>
          </table>
        </div>
      `)
      continue
    }

    const paragraph = [trimmed]
    i += 1
    while (i < lines.length) {
      const next = lines[i].trim()
      if (
        !next ||
        isHeadingLine(next) ||
        isUnorderedListLine(next) ||
        isOrderedListLine(next) ||
        isBlockquoteLine(next) ||
        isHorizontalRule(next) ||
        (next.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) ||
        next.startsWith('```')
      ) {
        break
      }
      paragraph.push(next)
      i += 1
    }

    chunks.push(`<p class="markdown-paragraph">${renderInline(paragraph.join(' '))}</p>`)
  }

  return chunks.join('')
}
