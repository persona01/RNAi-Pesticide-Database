import { computed, ref, watch } from 'vue'

const STORAGE_NAMESPACE = 'rnai.assistant.sessions.v1'
const DEFAULT_SUMMARY = 'New conversation'
const MAX_SUMMARY_LENGTH = 56

let sessionSeed = 0

const createSessionObject = () => ({
  id: `session-${Date.now()}-${sessionSeed++}`,
  summary: DEFAULT_SUMMARY,
  titleSource: 'auto',
  createdAt: Date.now(),
  updatedAt: Date.now(),
  messages: [],
})

const isBrowser = () => typeof window !== 'undefined' && Boolean(window.localStorage)

const firstSentence = (text) => {
  const normalized = String(text || '').replace(/\s+/g, ' ').trim()
  if (!normalized) return DEFAULT_SUMMARY

  const match = normalized.match(/^(.+?[.!?;:])(\s|$)/)
  const sentence = match ? match[1] : normalized
  return sentence.length > MAX_SUMMARY_LENGTH ? `${sentence.slice(0, MAX_SUMMARY_LENGTH).trim()}...` : sentence
}

const sanitizeSessions = (value) => {
  if (!Array.isArray(value)) return []
  return value
    .filter((session) => session && typeof session === 'object' && typeof session.id === 'string')
    .map((session) => ({
      id: session.id,
      summary: typeof session.summary === 'string' && session.summary.trim() ? session.summary : DEFAULT_SUMMARY,
      titleSource: session.titleSource === 'custom' ? 'custom' : 'auto',
      createdAt: Number(session.createdAt) || Date.now(),
      updatedAt: Number(session.updatedAt) || Date.now(),
      messages: Array.isArray(session.messages) ? session.messages : [],
    }))
}

const getStorageKey = (storageScope = '') => {
  if (storageScope) {
    return `${STORAGE_NAMESPACE}:${storageScope}`
  }

  if (typeof window === 'undefined') {
    return STORAGE_NAMESPACE
  }

  const host = window.location?.host?.trim()
  return host ? `${STORAGE_NAMESPACE}:${host}` : STORAGE_NAMESPACE
}

const loadStoredState = (storageKey) => {
  if (!isBrowser()) return null

  try {
    const raw = window.localStorage.getItem(storageKey)
    if (!raw) return null

    const parsed = JSON.parse(raw)
    const sessions = sanitizeSessions(parsed?.sessions)
    if (!sessions.length) return null

    return {
      sessions,
    }
  } catch (error) {
    console.warn('Failed to read assistant sessions from localStorage:', error)
    return null
  }
}

const persistState = (storageKey, sessions, activeSessionId) => {
  if (!isBrowser()) return

  try {
    window.localStorage.setItem(storageKey, JSON.stringify({
      sessions,
      activeSessionId,
    }))
  } catch (error) {
    console.warn('Failed to persist assistant sessions:', error)
  }
}

export const useAssistantSessions = (storageScope = '') => {
  const storageKey = getStorageKey(storageScope)
  const stored = loadStoredState(storageKey)
  const sessions = ref(stored?.sessions || [])
  const activeSessionId = ref(null)

  const currentSession = computed(
    () => sessions.value.find((session) => session.id === activeSessionId.value) || null
  )

  const currentMessages = computed(() => currentSession.value?.messages || [])

  watch(
    [sessions, activeSessionId],
    ([nextSessions, nextActiveSessionId]) => persistState(storageKey, nextSessions, nextActiveSessionId),
    { deep: true }
  )

  const createNewSession = () => {
    const newSession = createSessionObject()
    sessions.value = [newSession, ...sessions.value]
    activeSessionId.value = newSession.id
    return newSession
  }

  const selectSession = (sessionId) => {
    if (sessions.value.some((session) => session.id === sessionId)) {
      activeSessionId.value = sessionId
    }
  }

  const deleteSession = (sessionId) => {
    const nextSessions = sessions.value.filter((session) => session.id !== sessionId)
    if (!nextSessions.length) {
      const newSession = createSessionObject()
      sessions.value = [newSession]
      activeSessionId.value = newSession.id
      return
    }

    sessions.value = nextSessions
    if (activeSessionId.value === sessionId) {
      activeSessionId.value = nextSessions[0].id
    }
  }

  const appendMessageToSession = (sessionId, message) => {
    sessions.value = sessions.value.map((session) =>
      session.id === sessionId
        ? { ...session, updatedAt: Date.now(), messages: [...session.messages, message] }
        : session
    )
  }

  const updateSessionSummary = (sessionId, query) => {
    sessions.value = sessions.value.map((session) =>
      session.id === sessionId && session.titleSource !== 'custom'
        ? { ...session, summary: firstSentence(query), titleSource: 'auto', updatedAt: Date.now() }
        : session
    )
  }

  const updateSessionTitle = (sessionId, title) => {
    const nextTitle = String(title || '').replace(/\s+/g, ' ').trim()
    if (!nextTitle) return false

    let updated = false
    sessions.value = sessions.value.map((session) => {
      if (session.id !== sessionId) return session
      updated = true
      return {
        ...session,
        summary: nextTitle,
        titleSource: 'custom',
        updatedAt: Date.now(),
      }
    })

    return updated
  }

  return {
    sessions,
    activeSessionId,
    currentSession,
    currentMessages,
    createNewSession,
    selectSession,
    deleteSession,
    appendMessageToSession,
    updateSessionSummary,
    updateSessionTitle,
  }
}
