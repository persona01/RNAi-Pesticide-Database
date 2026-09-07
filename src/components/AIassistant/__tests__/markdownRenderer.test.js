import { describe, expect, it } from 'vitest'
import { renderMarkdown, sanitizeHref } from '../markdownRenderer.js'

describe('renderMarkdown', () => {
  it('renders headings, lists, quotes, rules, tables, and code blocks', () => {
    const html = renderMarkdown(`
# Title

> quoted line
> another line

- first item
* second item
1. third item

---

| Col A | Col B |
| --- | --- |
| v1 | v2 |

\`\`\`js
const x = 1
\`\`\`

Visit [site](https://example.com)
    `)

    expect(html).toContain('<h1 class="markdown-heading markdown-h1">Title</h1>')
    expect(html).toContain('<blockquote class="markdown-blockquote">')
    expect(html).toContain('<ul class="markdown-list">')
    expect(html).toContain('<ol class="markdown-list">')
    expect(html).toContain('<hr class="markdown-rule" />')
    expect(html).toContain('<table class="markdown-table">')
    expect(html).toContain('<div class="markdown-code-language">js</div>')
    expect(html).toContain('<a href="https://example.com" target="_blank" rel="noopener noreferrer">site</a>')
  })

  it('rejects unsafe link protocols', () => {
    expect(sanitizeHref('javascript:alert(1)')).toBe('')
    expect(sanitizeHref('mailto:team@example.com')).toBe('mailto:team@example.com')
  })
})
