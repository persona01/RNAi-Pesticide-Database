<template>
  <q-page class="assistant-page">
    <div class="assistant-shell">
      <aside class="history-sidebar">
        <div class="sidebar-header">
          <div class="sidebar-title">History</div>
          <q-btn
            flat
            round
            icon="add"
            color="primary"
            @click="createNewSession"
          >
            <q-tooltip>New chat</q-tooltip>
          </q-btn>
        </div>

        <div class="history-list">
          <button
            v-for="session in sessions"
            :key="session.id"
            class="history-item"
            :class="{ active: session.id === activeSessionId }"
            @click="selectSession(session.id)"
          >
            <span class="history-indicator"></span>
            <span class="history-summary">{{ session.summary }}</span>
          </button>
        </div>
      </aside>

      <section class="workspace-panel">
        <header class="workspace-header">
          <div>
            <div class="workspace-eyebrow">AI Assistant</div>
            <h1 class="workspace-title">Ask about the RNA pesticide database</h1>
          </div>
          <div class="workspace-status">
            <span class="status-dot" :class="{ busy: isSearching }"></span>
            <span>{{ isSearching ? 'Thinking' : 'Ready' }}</span>
          </div>
        </header>

        <div v-if="currentMessages.length === 0" class="suggestion-grid">
          <button
            v-for="item in suggestedQuestions"
            :key="item"
            class="suggestion-chip"
            type="button"
            @click="useSuggestion(item)"
          >
            <span class="suggestion-chip-text">{{ item }}</span>
            <q-tooltip
              content-class="suggestion-tooltip"
              anchor="top middle"
              self="bottom middle"
              :offset="[0, 10]"
            >
              {{ item }}
            </q-tooltip>
          </button>
        </div>

        <div class="answer-panel" ref="answerScrollContainer">
          <template v-for="(msg, index) in currentMessages" :key="`${activeSessionId}-${index}`">
            <article v-if="msg.role === 'user'" class="turn-block question-block">
              <div class="question-label">Question</div>
              <div class="question-text">{{ msg.content }}</div>
            </article>

            <article v-else class="turn-block answer-block">
              <div class="answer-header">
                <div class="assistant-icon">
                  <q-icon name="smart_toy" size="18px" />
                </div>
                <div>
                  <div class="answer-title">Assistant response</div>
                  <div class="answer-subtitle">Structured results and suggested actions</div>
                </div>
              </div>

              <div class="answer-body">
                <div v-if="msg.error" class="assistant-error-card">
                  <div class="assistant-error-text">{{ msg.content || ERROR_MESSAGE }}</div>
                  <q-btn
                    dense
                    unelevated
                    color="primary"
                    icon="refresh"
                    label="Retry"
                    class="assistant-error-retry"
                    @click="retryAssistantQuery(activeSessionId, msg.retryQuery || '')"
                  />
                </div>

                <MarkdownAnswer
                  v-else-if="msg.markdown"
                  :content="msg.markdown"
                  class="answer-markdown"
                />

                <template v-else v-for="(part, pIdx) in (msg.parts || parseMessageContent(msg.content))" :key="pIdx">
                  <div v-if="part.type === 'text'" class="answer-text">{{ part.content }}</div>

                  <div v-else-if="part.type === 'sql'" class="answer-card sql-card">
                    <div class="card-header">
                      <span class="card-title">Generated SQL</span>
                    </div>

                      <details class="sql-code-toggle">
                        <summary class="toggle-summary">
                          <q-icon name="code" size="16px" class="q-mr-xs" />
                          Show query
                        </summary>
                        <pre class="sql-code-pre"><code>{{ part.content }}</code></pre>
                      </details>

                      <div v-if="part.loading" class="card-loading">
                        <q-spinner size="18px" />
                        <span>Executing database query...</span>
                      </div>

                      <div v-if="part.error" class="card-error">
                        <q-icon name="error" size="16px" />
                        <span>{{ part.error }}</span>
                      </div>

                      <div v-if="part.data" class="sql-result-table">
                        <q-table
                          dense
                          flat
                          bordered
                          :rows="part.data.rows"
                          :columns="part.data.columns.map(c => ({ name: c, label: c, field: c, sortable: true, align: 'left' }))"
                          :rows-per-page-options="[5, 10, 20]"
                          class="text-caption"
                          style="max-height: 320px;"
                        />
                      </div>
                    </div>

                  <div v-else-if="part.type === 'json' && part.intents" class="answer-card intent-card">
                    <div class="card-header">
                      <span class="card-title">Relevant databases</span>
                    </div>
                    <div class="intent-list">
                      <div v-for="(intent, iIdx) in part.intents" :key="iIdx" class="intent-item">
                        <q-icon name="north_east" size="14px" />
                        <span class="intent-route">{{ String(intent.route).toUpperCase() }}</span>
                        <span class="intent-search">"{{ intent.search }}"</span>
                      </div>
                    </div>
                    <q-btn
                      size="sm"
                      unelevated
                      color="primary"
                      icon="open_in_new"
                      :label="`Open ${part.intents.length} Page(s)`"
                      @click="openRoutingIntents(part.intents)"
                    />
                  </div>
                </template>

                <div v-if="msg.aiNavigation?.length" class="answer-card ai-browser-card">
                  <div class="card-header">
                    <span class="card-title">Open results in browser</span>
                  </div>
                  <div class="ai-browser-action-list">
                    <q-btn
                      v-for="item in msg.aiNavigation"
                      :key="item.table"
                      size="sm"
                      unelevated
                      color="primary"
                      icon="open_in_new"
                      :label="`Open ${item.table.toUpperCase()} browser`"
                      @click="openAiContextTable(item.table, msg.searchableFocus || [])"
                    />
                  </div>
                </div>
              </div>
            </article>
          </template>

          <article v-if="isSearching" class="turn-block answer-block loading-block">
            <div class="answer-header">
              <div class="assistant-icon">
                <q-icon name="smart_toy" size="18px" />
              </div>
              <div>
                <div class="answer-title">Assistant response</div>
                <div class="answer-subtitle">Preparing the next result</div>
              </div>
            </div>
            <div class="loading-state">
              <q-spinner-dots size="28px" color="primary" />
            </div>
          </article>
        </div>

        <div class="composer-panel">
          <div class="composer-meta">
            <div class="composer-title">Ask a new question</div>
          </div>
          <q-input
            v-model="inputQuery"
            type="textarea"
            autogrow
            borderless
            class="composer-input"
            ref="composerInputRef"
            :disable="isSearching"
            @keyup.enter.exact.prevent="handleSearch"
          />
          <div class="composer-actions">
            <div class="composer-tip">Enter sends your question</div>
            <q-btn
              unelevated
              color="primary"
              icon="send"
              label="Send"
              :loading="isSearching"
              :disable="!inputQuery.trim()"
              @click="handleSearch"
            />
          </div>
        </div>
      </section>
    </div>
  </q-page>
</template>

<script setup>
import { computed, markRaw, nextTick, ref } from 'vue'
import { useRouter } from 'vue-router'
import { sendAiChatMessage } from 'src/api/api.js'
import MarkdownAnswer from 'src/components/AIassistant/MarkdownAnswer.vue'

const ERROR_MESSAGE = 'Sorry, the model channel is temporarily unavailable. Please try again later.'

const router = useRouter()
const inputQuery = ref('')
const isSearching = ref(false)
const answerScrollContainer = ref(null)
const composerInputRef = ref(null)

let sessionSeed = 0

const createSessionObject = () => ({
  id: `session-${Date.now()}-${sessionSeed++}`,
  summary: 'New conversation',
  messages: [],
})

const sessions = ref([createSessionObject()])
const activeSessionId = ref(sessions.value[0].id)

const currentSession = computed(
  () => sessions.value.find((session) => session.id === activeSessionId.value) || sessions.value[0]
)

const currentMessages = computed(() => currentSession.value?.messages || [])

const suggestedQuestions = [
  'What is SIGS?',
  'How is VIGS different from HIGS?',
  'Can you pull up the SIGS data for Spodoptera exigua?',
  'Show me the HIGS records with High efficiency.',
  'How many entries do we have in MIGS?',
]

const firstSentence = (text) => {
  const normalized = String(text || '').replace(/\s+/g, ' ').trim()
  if (!normalized) return 'New conversation'

  const match = normalized.match(/^(.+?[.!?;:])(\s|$)/)
  const sentence = match ? match[1] : normalized
  return sentence.length > 56 ? `${sentence.slice(0, 56).trim()}...` : sentence
}

const updateSessionSummary = (sessionId, query) => {
  sessions.value = sessions.value.map((session) =>
    session.id === sessionId && session.summary === 'New conversation'
      ? { ...session, summary: firstSentence(query) }
      : session
  )
}

const createNewSession = () => {
  const newSession = createSessionObject()
  sessions.value = [newSession, ...sessions.value]
  activeSessionId.value = newSession.id
  inputQuery.value = ''
}

const useSuggestion = (question) => {
  inputQuery.value = question
  nextTick(() => {
    composerInputRef.value?.focus?.()
  })
}

const selectSession = (sessionId) => {
  activeSessionId.value = sessionId
  nextTick(scrollToBottom)
}

const appendMessageToSession = (sessionId, message) => {
  sessions.value = sessions.value.map((session) =>
    session.id === sessionId
      ? { ...session, messages: [...session.messages, message] }
      : session
  )
}

const scrollToBottom = () => {
  if (!answerScrollContainer.value) return
  answerScrollContainer.value.scrollTop = answerScrollContainer.value.scrollHeight
}

const parseMessageContent = (content) => {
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

const normalizeSearchableFocus = (items) => {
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

const buildAiNavigation = (response) => {
  const tables = response?.metadata?.tables || response?.metadata?.plan_summary?.tables
  if (!Array.isArray(tables)) return []
  return [...new Set(tables.map((table) => String(table || '').trim()).filter(Boolean))]
    .map((table) => ({ table }))
}

const retryAssistantQuery = async (sessionId, query) => {
  if (!query || isSearching.value) return
  activeSessionId.value = sessionId
  inputQuery.value = query
  await handleSearch()
}

const buildAssistantMessage = (response) => {
  const content = response?.content || response?.answer || response?.text || response?.choices?.[0]?.message?.content || ''
  const markdown = typeof response?.markdown === 'string' ? response.markdown : ''
  const parts = []
  const searchableFocus = normalizeSearchableFocus(response?.searchable_focus)
  const aiNavigation = buildAiNavigation(response, searchableFocus)

  if (markdown) {
    return {
      role: 'assistant',
      content,
      markdown,
      parts,
      searchableFocus,
      aiNavigation,
    }
  }

  if (response?.mode === 'sql_result') {
    if (content) {
      parts.push({ type: 'text', content })
    }
    parts.push({
      type: 'sql',
      content: response.sql_query || '',
      loading: false,
      error: null,
      data: response.sql_result ? markRaw(response.sql_result) : null,
    })
  } else if (response?.mode === 'sql_error') {
    if (content) {
      parts.push({ type: 'text', content })
    }
    parts.push({
      type: 'sql',
      content: response.sql_query || '',
      loading: false,
      data: null,
      error: response.sql_error || 'SQL execution failed',
    })
  } else {
    parts.push(...parseMessageContent(content))
  }

  return {
    role: 'assistant',
    content,
    parts,
    searchableFocus,
    aiNavigation,
  }
}

const normalizeRoute = (route) => {
  if (route === 'others' || route === 'potential-target') {
    return 'potential-target-genes'
  }
  return route
}

const openRoutingIntents = (intents) => {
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

const openAiContextTable = (table, focus) => {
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

const handleSearch = async () => {
  const query = inputQuery.value.trim()
  if (!query || isSearching.value || !currentSession.value) return

  const sessionId = currentSession.value.id
  appendMessageToSession(sessionId, { role: 'user', content: query })
  updateSessionSummary(sessionId, query)

  inputQuery.value = ''
  isSearching.value = true
  await nextTick(scrollToBottom)

  try {
    const session = sessions.value.find((item) => item.id === sessionId)
    const response = await sendAiChatMessage(
      (session?.messages || []).map((message) => ({ role: message.role, content: message.content }))
    )

    const assistantMessage = buildAssistantMessage(response)
    appendMessageToSession(sessionId, assistantMessage)
    await nextTick(scrollToBottom)
  } catch (error) {
    appendMessageToSession(sessionId, {
      role: 'assistant',
      content: error?.response?.data?.error || ERROR_MESSAGE,
      error: true,
      retryQuery: query,
    })
    console.error('Assistant request failed:', error)
  } finally {
    isSearching.value = false
    await nextTick(scrollToBottom)
  }
}
</script>

<style scoped>
.assistant-page {
  min-height: 100vh;
  background:
    radial-gradient(circle at top left, rgba(27, 94, 32, 0.08), transparent 28%),
    linear-gradient(180deg, #f8f9f7 0%, #f3f4f2 100%);
}

.assistant-shell {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  gap: 24px;
  min-height: 100vh;
  padding: 24px;
}

.history-sidebar,
.workspace-panel,
.composer-panel,
.turn-block {
  background: rgba(255, 255, 255, 0.96);
  border: 1px solid #e5e7eb;
  box-shadow: 0 16px 50px rgba(17, 24, 39, 0.06);
}

.history-sidebar {
  display: flex;
  flex-direction: column;
  border-radius: 28px;
  padding: 18px;
}

.sidebar-header,
.workspace-header,
.composer-actions,
.card-header,
.answer-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.sidebar-header {
  gap: 16px;
  margin-bottom: 18px;
}

.workspace-eyebrow {
  font-size: 0.78rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: #5f6b63;
  margin-bottom: 6px;
}

.workspace-title {
  margin: 0;
  color: #111827;
}

.sidebar-title {
  font-size: 1.22rem;
  font-weight: 700;
  line-height: 1.2;
  letter-spacing: 0.01em;
  color: #111827;
  margin: 0;
}

.history-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  overflow-y: auto;
}

.history-item {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 13px 14px;
  border: 1px solid transparent;
  border-radius: 18px;
  background: #f8f8f6;
  color: #111827;
  text-align: left;
  cursor: pointer;
  transition: all 0.2s ease;
}

.history-item:hover {
  border-color: #d9e2db;
  background: #f1f5f2;
}

.history-item.active {
  background: #ffffff;
  border-color: rgba(27, 94, 32, 0.24);
  box-shadow: inset 0 0 0 1px rgba(27, 94, 32, 0.08);
}

.history-indicator {
  width: 10px;
  height: 10px;
  flex: 0 0 10px;
  border-radius: 999px;
  background: #c9d0cb;
}

.history-item.active .history-indicator,
.status-dot {
  background: #1b5e20;
}

.history-summary {
  font-size: 0.95rem;
  line-height: 1.45;
  display: -webkit-box;
  line-clamp: 2;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.workspace-panel {
  display: flex;
  flex-direction: column;
  min-height: calc(100vh - 48px);
  border-radius: 32px;
  padding: 24px;
}

.workspace-header {
  gap: 20px;
  padding-bottom: 18px;
  border-bottom: 1px solid #edf0ec;
}

.workspace-title {
  font-size: clamp(1.7rem, 2vw, 2.3rem);
  line-height: 1.15;
}

.workspace-status {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 999px;
  background: #f7faf7;
  color: #1f2937;
  font-size: 0.92rem;
  white-space: nowrap;
}

.status-dot {
  width: 10px;
  height: 10px;
  border-radius: 999px;
  box-shadow: 0 0 0 6px rgba(27, 94, 32, 0.08);
}

.status-dot.busy {
  background: #2e7d32;
  animation: pulse 1.2s infinite ease-in-out;
}

.answer-panel {
  flex: 1;
  overflow-y: auto;
  padding: 22px 4px 8px;
}

.welcome-icon,
.assistant-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #1b5e20;
  background: rgba(27, 94, 32, 0.08);
  border-radius: 16px;
}

.welcome-icon {
  width: 52px;
  height: 52px;
  margin-bottom: 18px;
}

.assistant-icon {
  width: 38px;
  height: 38px;
  flex: 0 0 38px;
}

.welcome-copy,
.answer-subtitle,
.composer-hint,
.composer-tip {
  color: #6b7280;
}

.suggestion-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  justify-items: stretch;
  align-items: stretch;
  width: 100%;
  margin: 20px auto 0;
}

.suggestion-chip {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 72px;
  padding: 14px 16px;
  border: 1px solid #2e7d32;
  border-radius: 18px;
  background: #f2f3f0;
  color: #8aab8e;
  font-family: Georgia, 'Times New Roman', serif;
  font-size: 0.98rem;
  line-height: 1.5;
  text-align: center;
  cursor: pointer;
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}

.suggestion-chip:hover {
  transform: translateY(-1px);
  box-shadow: 0 10px 24px rgba(27, 94, 32, 0.08);
  border-color: #1b5e20;
}

.suggestion-chip-text {
  display: block;
}

:global(.suggestion-tooltip) {
  border: 1px solid #2e7d32;
  background: #f2f3f0;
  color: #8aab8e;
  font-family: Georgia, 'Times New Roman', serif;
  font-size: 0.96rem;
  line-height: 1.5;
  border-radius: 14px;
  box-shadow: 0 10px 24px rgba(17, 24, 39, 0.08);
  max-width: 340px;
  text-align: center;
}

.turn-block {
  border-radius: 28px;
  padding: 22px;
  margin-bottom: 18px;
}

.question-block {
  max-width: 720px;
  margin-left: auto;
  background: #e8f5e9;
  border-color: #c8e6c9;
  color: #000000;
  box-shadow: 0 18px 40px rgba(27, 94, 32, 0.1);
}

.question-label {
  font-size: 0.78rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #2e7d32;
  margin-bottom: 10px;
}

.question-text {
  font-size: 1.02rem;
  line-height: 1.7;
}

.answer-block {
  max-width: 920px;
}

.answer-header {
  align-items: flex-start;
  gap: 14px;
  justify-content: flex-start;
  margin-bottom: 16px;
}

.answer-title {
  font-weight: 600;
  color: #111827;
}

.answer-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.assistant-error-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 16px 18px;
  border-radius: 18px;
  border: 1px solid #f2c7c7;
  background: linear-gradient(180deg, #fff7f7 0%, #fffdfd 100%);
}

.assistant-error-text {
  color: #7f1d1d;
  font-weight: 600;
  line-height: 1.6;
}

.assistant-error-retry {
  flex-shrink: 0;
}

.answer-text {
  color: #111827;
  line-height: 1.75;
  font-size: 0.98rem;
  white-space: pre-wrap;
  word-break: break-word;
}

.answer-card {
  border: 1px solid #e6ebe5;
  border-radius: 22px;
  background: #fcfcfb;
  padding: 16px;
}

.card-title,
.composer-title {
  font-size: 0.96rem;
  font-weight: 600;
  color: #111827;
}

.toggle-summary {
  display: inline-flex;
  align-items: center;
  color: #1f2937;
  cursor: pointer;
  font-size: 0.9rem;
}

.sql-code-toggle {
  margin-bottom: 12px;
}

.sql-code-pre {
  margin: 10px 0 0;
  padding: 12px;
  border-radius: 16px;
  overflow-x: auto;
  background: #f3f5f3;
  color: #111827;
  font-size: 0.84rem;
}

.card-loading,
.card-error,
.loading-state,
.intent-item,
.composer-actions {
  display: flex;
  align-items: center;
}

.card-loading,
.card-error {
  gap: 8px;
  padding: 12px;
  border-radius: 14px;
  font-size: 0.9rem;
}

.card-loading {
  background: #f6faf6;
  color: #38523b;
}

.card-error {
  background: #fff5f5;
  color: #b3261e;
}

.intent-card {
  background: #fbfdfb;
  border-color: rgba(27, 94, 32, 0.16);
}

.ai-browser-card {
  background: #f8fcf6;
  border-color: rgba(27, 94, 32, 0.18);
}

.ai-browser-action-list {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 14px;
}

.intent-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 12px 0 16px;
}

.intent-item {
  gap: 8px;
  color: #1f2937;
  font-size: 0.92rem;
}

.intent-route {
  font-weight: 700;
  color: #1b5e20;
}

.intent-search {
  color: #4b5563;
}

.loading-block {
  min-height: 120px;
}

.loading-state {
  justify-content: center;
  min-height: 60px;
}

.composer-panel {
  border-radius: 28px;
  margin-top: 18px;
  padding: 20px 22px;
}

.composer-meta {
  margin-bottom: 12px;
}

.composer-input {
  min-height: 104px;
  padding: 14px 16px;
  border: 1px solid #e5e7eb;
  border-radius: 22px;
  background: #fafaf8;
  font-size: 1rem;
}

.composer-actions {
  justify-content: space-between;
  margin-top: 14px;
}

@keyframes pulse {
  0%, 100% { transform: scale(1); opacity: 1; }
  50% { transform: scale(1.08); opacity: 0.7; }
}

@media (max-width: 1024px) {
  .assistant-shell {
    grid-template-columns: 260px minmax(0, 1fr);
    gap: 18px;
    padding: 18px;
  }

  .workspace-panel {
    min-height: calc(100vh - 36px);
  }
}

@media (max-width: 768px) {
  .assistant-shell {
    grid-template-columns: 1fr;
  }

  .history-sidebar {
    order: 2;
  }

  .workspace-panel {
    order: 1;
    min-height: auto;
  }

  .workspace-header,
  .composer-actions {
    flex-direction: column;
    align-items: flex-start;
  }

  .question-block,
  .answer-block,
  .suggestion-grid {
    max-width: 100%;
  }
}
</style>
