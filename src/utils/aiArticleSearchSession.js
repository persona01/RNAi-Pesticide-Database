export const AI_ARTICLE_SEARCH_SESSION_HEADER = 'X-AI-Article-Search-Session'
const AI_ARTICLE_SEARCH_SESSION_STORAGE_KEY = 'AI_article_search-session-id'

export function getAIArticleSearchSessionId() {
  let sessionId = window.localStorage.getItem(AI_ARTICLE_SEARCH_SESSION_STORAGE_KEY)

  if (!sessionId) {
    sessionId = window.crypto?.randomUUID?.() || `AI-article-search-session-${Date.now()}-${Math.random().toString(16).slice(2)}`
    window.localStorage.setItem(AI_ARTICLE_SEARCH_SESSION_STORAGE_KEY, sessionId)
  }

  return sessionId
}

