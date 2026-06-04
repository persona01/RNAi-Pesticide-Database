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
  const tables = response?.metadata?.tables || response?.metadata?.plan_summary?.tables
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
    .slice(0, 3)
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

export const normalizeCorrectionCandidates = (items) => normalizeClarificationOptions(items)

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
  const content = response?.content || response?.answer || response?.text || response?.choices?.[0]?.message?.content || ''
  const markdown = typeof response?.markdown === 'string' ? response.markdown : ''
  const parts = []
  const searchableFocus = normalizeSearchableFocus(response?.searchable_focus)
  const aiNavigation = buildAiNavigation(response)
  const followupQuestions = response?.mode === 'query_correction' ? [] : normalizeFollowupQuestions(response?.followup_questions)
  const clarificationOptions = normalizeClarificationOptions(response?.clarification_options)
  const correctionCandidates = normalizeCorrectionCandidates(response?.correction_candidates)
  const suggestionGroups = normalizeSuggestionGroups(response?.suggestion_groups)
  const sqlPayload = response?.sql_result || response?.data || null
  const hasSqlPayload = response?.mode === 'sql_result' || response?.mode === 'sql_error' || Boolean(response?.sql_query || sqlPayload)

  if (response?.mode === 'error') {
    return {
      role: 'assistant',
      content,
      error: true,
      retryQuery: response?.retry_query || '',
    }
  }

  if (hasSqlPayload) {
    if (content) {
      parts.push({ type: 'text', content })
    }
    parts.push({
      type: 'sql',
      content: response?.sql_query || '',
      loading: false,
      error: response?.mode === 'sql_error' ? (response?.sql_error || 'SQL execution failed') : null,
      data: response?.mode === 'sql_error' ? null : sqlPayload ? markRaw(sqlPayload) : null,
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
      correctionCandidates,
      suggestionGroups,
    }
  }

  if (markdown) {
    return {
      role: 'assistant',
      content,
      markdown,
      parts,
      searchableFocus,
      aiNavigation,
      followupQuestions,
      clarificationOptions,
      correctionCandidates,
      suggestionGroups,
    }
  }

  parts.push(...parseMessageContent(content))

  return {
    role: 'assistant',
    content,
    parts,
    searchableFocus,
    aiNavigation,
    followupQuestions,
    clarificationOptions,
    correctionCandidates,
    suggestionGroups,
  }
}

export const normalizeRoute = (route) => {
  if (route === 'others' || route === 'potential-target') {
    return 'others'
  }
  return route
}
