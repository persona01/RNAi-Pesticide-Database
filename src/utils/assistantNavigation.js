import { normalizeRoute } from 'src/components/AIassistant/assistantResponseAdapter.js'

/**
 * Open routing intents in new browser tabs.
 * @param {Array<{route: string, search: string, column?: string|null}>} intents
 * @param {import('vue-router').Router} router
 */
export const openRoutingIntents = (intents, router) => {
  intents.forEach((intent) => {
    const route = normalizeRoute(intent.route)
    const resolved = router.resolve({
      path: `/${route}`,
      query: {
        search: intent.search,
        column: intent.column || undefined,
      },
    })
    window.open(resolved.href, '_blank')
  })
}

/**
 * Open an AI context table in a new browser tab.
 * @param {string} table
 * @param {Array} focus - searchable focus items
 * @param {import('vue-router').Router} router
 */
export const openAiContextTable = (table, focus, router) => {
  const route = normalizeRoute(table)
  const contextKey = `ai-context-${Date.now()}-${Math.random().toString(36).slice(2)}`
  const first = focus[0]
  window.sessionStorage.setItem(contextKey, JSON.stringify({
    table,
    searchable_focus: focus,
    created_at: Date.now(),
  }))
  const resolved = router.resolve({
    path: `/${route}`,
    query: {
      aiNav: '1',
      aiContext: contextKey,
      search: first?.value || undefined,
      column: first?.column || undefined,
    },
  })
  window.open(resolved.href, '_blank')
}