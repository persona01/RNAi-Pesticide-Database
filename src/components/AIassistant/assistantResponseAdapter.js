import { markRaw } from 'vue'

export const ERROR_MESSAGE = 'The model is busy. Please try again later.'

export const parseMessageContent = (content) => {
  if (!content) return []
  const parts = []
  const regex = /```(sql|json)\s*\n([\s\S]*?)\n\s*```/gi
  let lastIndex = 0
  let match

  while ((match = regex.exec(content)) !== null) {
    if (match.index > lastIndex) {
      parts.push({ type: 'text', content: content.substring(lastIndex, match.index) })
    }

    const lang = match[1].toLowerCase()
    const code = match[2].trim()

    if (lang === 'json') {
      try {
        const intents = JSON.parse(code)
        if (Array.isArray(intents) && intents.length > 0 && intents[0].route) {
          parts.push({ type: 'json', content: code, intents })
        } else {
          parts.push({ type: 'text', content: match[0] })
        }
      } catch {
        parts.push({ type: 'text', content: match[0] })
      }
    } else {
      parts.push({ type: 'sql', content: code })
    }

    lastIndex = regex.lastIndex
  }

  if (lastIndex < content.length) {
    parts.push({ type: 'text', content: content.substring(lastIndex) })
  }

  return parts
}

export const normalizeSearchableFocus = (items) => {
  if (!Array.isArray(items)) return []
  return items
    .filter((item) => item && typeof item === 'object' && typeof item.value === 'string' && item.value.trim())
    .map((item) => ({
      label: item.label || (item.column ? `${item.column} · ${item.value}` : item.value),
      value: item.value,
      column: item.column || null,
      operator: item.operator || '=',
      source: item.source || 'validated_plan_filter',
    }))
}

export const buildAiNavigation = (response) => {
  const tables = response?.kind === 'navigation'
    ? response.routes
    : response?.metadata?.tables || response?.metadata?.plan_summary?.tables
  if (!Array.isArray(tables)) return []
  return [...new Set(tables.map((table) => String(table || '').trim()).filter(Boolean))]
    .map((table) => ({ table }))
}

export const normalizeFollowupQuestions = (items) => {
  if (!Array.isArray(items)) return []
  const seen = new Set()
  return items
    .map((item) => String(item || '').replace(/\s+/g, ' ').trim())
    .filter((item) => {
      if (!item) return false
      const key = item.toLowerCase()
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
    .slice(0, 2)
}

export const normalizeClarificationOptions = (items) => {
  if (!Array.isArray(items)) return []
  const seen = new Set()
  return items
    .map((item) => ({
      label: String(item?.label || item?.value || '').replace(/\s+/g, ' ').trim(),
      value: String(item?.value || item?.label || '').replace(/\s+/g, ' ').trim(),
    }))
    .filter((item) => {
      if (!item.label || !item.value) return false
      const key = item.value.toLowerCase()
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
}

export const normalizeAnswerDataResults = (items) => {
  if (!Array.isArray(items)) return []
  return items
    .map((item) => {
      const rows = Array.isArray(item?.rows) ? item.rows.filter((row) => row && typeof row === 'object') : []
      const columns = Array.isArray(item?.columns)
        ? item.columns.map((column) => String(column || '').trim()).filter(Boolean)
        : rows.length
          ? Object.keys(rows[0])
          : []
      if (!rows.length || !columns.length) return null
      return {
        type: 'sql',
        content: item?.sql || '',
        loading: false,
        error: null,
        data: markRaw({
          columns,
          rows,
          row_count: Number.isFinite(Number(item?.row_count)) ? Number(item.row_count) : rows.length,
          warnings: Array.isArray(item?.warnings) ? item.warnings : [],
        }),
      }
    })
    .filter(Boolean)
}

export const normalizeSuggestionGroups = (items) => {
  if (!Array.isArray(items)) return []
  return items
    .map((group) => {
      if (!group || typeof group !== 'object') return null
      const label = String(group.label || '').replace(/\s+/g, ' ').trim()
      if (!label) return null
      const suggestions = Array.isArray(group.suggestions)
        ? [...new Set(group.suggestions.map((s) => String(s || '').replace(/\s+/g, ' ').trim()).filter(Boolean))]
        : []
      return suggestions.length ? { label, suggestions } : null
    })
    .filter(Boolean)
}

export const buildAssistantMessage = (response) => {
  const content = response?.content || response?.message || ''
  const markdown = typeof response?.markdown === 'string' ? response.markdown : ''
  const parts = []
  const searchableFocus = normalizeSearchableFocus(response?.searchable_focus)
  const aiNavigation = buildAiNavigation(response)
  const followupQuestions = normalizeFollowupQuestions(response?.followup_questions)
  const clarificationOptions = normalizeClarificationOptions(response?.options)
  const answerDataParts = normalizeAnswerDataResults(response?.data_results)

  if (response?.kind === 'error') {
    return {
      role: 'assistant',
      content: response.message,
      error: true,
      errorCode: response.code,
      retryable: response.retryable,
    }
  }

  if (response?.kind === 'data_result') {
    if (content) {
      parts.push({ type: 'text', content })
    }
    parts.push({
      type: 'sql',
      content: response.sql || '',
      loading: false,
      error: null,
      data: markRaw({
        columns: response.columns,
        rows: response.rows,
        row_count: response.row_count,
        warnings: response.warnings,
      }),
    })

    return {
      role: 'assistant',
      content,
      markdown,
      parts,
      searchableFocus,
      aiNavigation,
      followupQuestions,
      clarificationOptions,
    }
  }

  if (response?.kind === 'navigation') {
    return {
      role: 'assistant',
      content: response.message,
      parts: [{ type: 'text', content: response.message }],
      aiNavigation,
      followupQuestions: [],
      clarificationOptions: [],
    }
  }

  if (response?.kind === 'clarification') {
    return {
      role: 'assistant',
      content: response.message,
      parts: [{ type: 'text', content: response.message }],
      aiNavigation: [],
      followupQuestions: [],
      clarificationOptions,
    }
  }

  if (response?.kind === 'answer' && markdown) {
    const answerParts = answerDataParts.length
      ? [{ type: 'text', content: markdown }, ...answerDataParts]
      : parts
    return {
      role: 'assistant',
      content,
      markdown,
      parts: answerParts,
      searchableFocus,
      aiNavigation,
      followupQuestions,
      clarificationOptions,
    }
  }

  if (!response?.kind) throw new Error('AssistantResponse.kind is required')
  parts.push(...parseMessageContent(content), ...answerDataParts)

  return {
    role: 'assistant',
    content,
    parts,
    searchableFocus,
    aiNavigation,
    followupQuestions,
    clarificationOptions,
  }
}

export const normalizeRoute = (route) => {
  if (route === 'others' || route === 'potential-target') {
    return 'others'
  }
  return route
}
