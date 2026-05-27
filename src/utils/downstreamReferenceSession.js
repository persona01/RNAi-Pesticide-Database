export const DOWNSTREAM_REFERENCE_SESSION_HEADER = 'X-Downstream-Reference-Session'
const DOWNSTREAM_REFERENCE_SESSION_STORAGE_KEY = 'downstream-reference-session-id'

export function getDownstreamReferenceSessionId() {
  let sessionId = window.localStorage.getItem(DOWNSTREAM_REFERENCE_SESSION_STORAGE_KEY)

  if (!sessionId) {
    sessionId = window.crypto?.randomUUID?.() || `downstream-session-${Date.now()}-${Math.random().toString(16).slice(2)}`
    window.localStorage.setItem(DOWNSTREAM_REFERENCE_SESSION_STORAGE_KEY, sessionId)
  }

  return sessionId
}
