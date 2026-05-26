<template>
  <div class="markdown-answer" v-html="renderedHtml"></div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  content: string
}>()

const renderedHtml = computed(() => renderMarkdown(props.content || ''))

const SAFE_LINK_PROTOCOLS = new Set(['http:', 'https:', 'mailto:'])

const escapeHtml = (value: string) => {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

const formatInline = (value: string) => {
  let text = escapeHtml(value)
  text = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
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

const sanitizeHref = (href: string) => {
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

const splitTableRow = (line: string) => {
  const cells: string[] = []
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

const isTableSeparator = (line: string) => {
  return /^\s*\|?(\s*:?-{3,}:?\s*\|)+\s*$/.test(line)
}

const renderMarkdown = (markdown: string) => {
  const lines = String(markdown || '').replace(/\r\n/g, '\n').split('\n')
  const chunks: string[] = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]
    const trimmed = line.trim()

    if (!trimmed) {
      i += 1
      continue
    }

    const headingMatch = trimmed.match(/^(#{2,3})\s+(.+)$/)
    if (headingMatch) {
      const level = headingMatch[1].length
      const text = formatInline(headingMatch[2].trim())
      chunks.push(`<h${level} class="markdown-heading markdown-h${level}">${text}</h${level}>`)
      i += 1
      continue
    }

    if (trimmed.startsWith('- ')) {
      const items: string[] = []
      while (i < lines.length && lines[i].trim().startsWith('- ')) {
        items.push(lines[i].trim().slice(2).trim())
        i += 1
      }
      chunks.push(`<ul class="markdown-list">${items.map((item) => `<li>${formatInline(item)}</li>`).join('')}</ul>`)
      continue
    }

    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = []
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, '').trim())
        i += 1
      }
      chunks.push(`<ol class="markdown-list">${items.map((item) => `<li>${formatInline(item)}</li>`).join('')}</ol>`)
      continue
    }

    if (trimmed.startsWith('```')) {
      const language = trimmed.slice(3).trim()
      const codeLines: string[] = []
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

    if (trimmed.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const header = splitTableRow(trimmed)
      i += 2
      const rows: string[][] = []
      while (i < lines.length && lines[i].trim().includes('|') && !lines[i].trim().startsWith('##')) {
        const row = splitTableRow(lines[i].trim())
        if (row.length) rows.push(row)
        i += 1
      }

      const headHtml = header.map((cell) => `<th>${formatInline(cell)}</th>`).join('')
      const bodyHtml = rows
        .map((row) => `<tr>${header.map((_, idx) => `<td>${formatInline(row[idx] || '')}</td>`).join('')}</tr>`)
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

    const paragraph: string[] = [trimmed]
    i += 1
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().match(/^(#{2,3})\s+(.+)$/) &&
      !lines[i].trim().startsWith('- ') &&
      !/^\d+\.\s+/.test(lines[i].trim()) &&
      !(lines[i].trim().includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
    ) {
      paragraph.push(lines[i].trim())
      i += 1
    }
    chunks.push(`<p class="markdown-paragraph">${formatInline(paragraph.join(' '))}</p>`)
  }

  return chunks.join('')
}
</script>

<style scoped>
.markdown-answer {
  display: grid;
  gap: 14px;
  color: #111827;
  line-height: 1.8;
  font-size: 0.98rem;
}

.markdown-answer :deep(h2),
.markdown-answer :deep(h3) {
  margin: 0;
  font-weight: 800;
  color: #0f172a;
}

.markdown-answer :deep(h2) {
  font-size: 1.18rem;
}

.markdown-answer :deep(h3) {
  font-size: 1.05rem;
}

.markdown-answer :deep(.markdown-paragraph) {
  margin: 0;
}

.markdown-answer :deep(.markdown-list) {
  margin: 0;
  padding-left: 1.2rem;
  display: grid;
  gap: 6px;
}

.markdown-answer :deep(.markdown-table-wrap) {
  overflow-x: auto;
  border: 1px solid #d7dce2;
  border-radius: 10px;
  background: #fff;
}

.markdown-answer :deep(.markdown-table) {
  width: 100%;
  border-collapse: collapse;
  min-width: 100%;
}

.markdown-answer :deep(.markdown-table th),
.markdown-answer :deep(.markdown-table td) {
  border: 1px solid #d7dce2;
  padding: 10px 12px;
  text-align: left;
  vertical-align: top;
}

.markdown-answer :deep(.markdown-table th) {
  background: #f8fafc;
  font-weight: 700;
}

.markdown-answer :deep(strong) {
  font-weight: 800;
}

.markdown-answer :deep(code) {
  padding: 0.1rem 0.3rem;
  border-radius: 4px;
  background: #f1f5f9;
  font-size: 0.92em;
}

.markdown-answer :deep(a) {
  color: #166534;
  text-decoration: underline;
  text-underline-offset: 3px;
}

.markdown-answer :deep(.markdown-code-block) {
  overflow: hidden;
  border-radius: 12px;
  border: 1px solid #d7dce2;
  background: #0f172a;
  color: #e5eefb;
}

.markdown-answer :deep(.markdown-code-language) {
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid rgba(226, 232, 240, 0.18);
  font-size: 0.8rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #cbd5e1;
}

.markdown-answer :deep(.markdown-code-block pre) {
  margin: 0;
  padding: 0.9rem 1rem;
  overflow-x: auto;
}

.markdown-answer :deep(.markdown-code-block code) {
  padding: 0;
  background: transparent;
  color: inherit;
}
</style>
