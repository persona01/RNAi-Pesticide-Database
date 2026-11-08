<template>
  <q-page class="assistant-page">
    <div class="assistant-shell">
      <AssistantHistoryPanel
        :sessions="sessions"
        :active-session-id="activeSessionId"
        @create="handleCreateSession"
        @select="handleSelectSession"
        @delete="deleteSession"
      />

      <section class="assistant-workspace" :class="{ 'is-hero-mode': isHeroMode }">
        <template v-if="isHeroMode">
          <div class="assistant-hero">
            <div class="hero-composer-wrap">
              <AssistantComposer
                v-model="inputQuery"
                variant="hero"
                :loading="isSearching"
                @send="handleSearch"
              />

              <div class="hero-suggestions" aria-label="Suggested questions">
                <div
                  v-for="(row, rowIndex) in heroSuggestedQuestionRows"
                  :key="rowIndex"
                  class="hero-suggestion-row"
                >
                  <button
                    v-for="item in row"
                    :key="item"
                    type="button"
                    class="hero-suggestion-chip"
                    :class="{ 'hero-suggestion-chip--full': row.length === 1 }"
                    @click="useSuggestion(item)"
                  >
                    <q-icon name="lightbulb" size="15px" />
                    <span>{{ item }}</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </template>

        <template v-else>
        <header class="workspace-header">
          <div class="workspace-title-wrap">
            <div class="workspace-eyebrow">RNAi Database</div>
            <div v-if="!isEditingTitle" class="workspace-title-row">
              <h1 class="workspace-title" @click="startTitleEdit">{{ currentSession?.summary || 'New conversation' }}</h1>
              <q-btn
                v-if="currentSession"
                flat
                round
                dense
                size="sm"
                icon="edit"
                class="workspace-title-edit"
                @click="startTitleEdit"
              >
                <q-tooltip>Edit title</q-tooltip>
              </q-btn>
            </div>
            <div v-else class="workspace-title-edit-row">
              <q-input
                ref="titleInputRef"
                v-model="titleDraft"
                type="text"
                dense
                borderless
                input-class="workspace-title-input-field"
                class="workspace-title-input"
                maxlength="80"
                @keydown.enter.exact.prevent="commitTitleEdit"
                @blur="commitTitleEdit"
              />
              <q-btn
                flat
                dense
                color="primary"
                icon="check"
                class="workspace-title-save"
                :disable="!titleDraft.trim()"
                @mousedown.prevent
                @click="commitTitleEdit"
              />
              <q-btn
                flat
                dense
                icon="close"
                class="workspace-title-cancel"
                @mousedown.prevent
                @click="cancelTitleEdit"
              />
            </div>
          </div>
          <div class="workspace-status">
            <span class="status-dot" :class="{ busy: isSearching }"></span>
            <span>{{ isStreaming && progress.status ? progress.status : isSearching ? 'Thinking' : 'Ready' }}</span>
          </div>
        </header>

        <AssistantMessageStream
          ref="messageStreamRef"
          :messages="currentMessages"
          :active-session-id="activeSessionId"
          :loading="isSearching"
          :is-streaming="isStreaming"
          :active-streaming-session-id="activeStreamingSessionId"
          :stream-status="streamStatus"
          :streamed-content="streamedContent"
          :suggestions="suggestedQuestions"
          :error-message="ERROR_MESSAGE"
          @use-suggestion="useSuggestion"
          @retry="retryAssistantQuery"
          @open-routing-intents="openRoutingIntents"
          @open-ai-context-table="openAiContextTable"
          @ask-followup="askFollowupQuestion"
          @answer-clarification="answerClarification"
          @customize-clarification="handleCustomizeClarification"
        />

        <div class="composer-dock">
          <AssistantComposer
            v-model="inputQuery"
            variant="compact"
            :loading="isSearching"
            @send="handleSearch"
          />
        </div>
        </template>
      </section>
    </div>
  </q-page>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAiChatStream } from 'src/composables/useAiChatStream.js'
import AssistantComposer from 'src/components/AIassistant/AssistantComposer.vue'
import AssistantHistoryPanel from 'src/components/AIassistant/AssistantHistoryPanel.vue'
import AssistantMessageStream from 'src/components/AIassistant/AssistantMessageStream.vue'
import { ERROR_MESSAGE } from 'src/components/AIassistant/assistantResponseAdapter.js'
import { useAssistantSessions } from 'src/components/AIassistant/useAssistantSessions.js'
import { openRoutingIntents as openRoutingIntentsUtil, openAiContextTable as openAiContextTableUtil } from 'src/utils/assistantNavigation.js'

const router = useRouter()
const {
  sendMessage: sendStreamMessage,
  isStreaming,
  progress,
  streamedContent,
  streamStatus,
  activeStreamingSessionId,
} = useAiChatStream()
const inputQuery = ref('')
const isSearching = ref(false)
const messageStreamRef = ref(null)
const titleInputRef = ref(null)
const isEditingTitle = ref(false)
const titleDraft = ref('')
const nextMessageIsClarificationChoice = ref(false)

const {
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
} = useAssistantSessions(typeof window !== 'undefined' ? window.location.host : '')

const suggestedQuestions = [
  'Explain how I can save filtered results as a CSV file.',
  'Explain knockdown efficiency in plain English.',
  'Find records for Spodoptera exigua.',
  'Which target pests have the highest record counts?',
  'Explain how I should think about designing RNA pesticides for Colorado potato beetle.',
]

const heroSuggestedQuestionRows = [
  suggestedQuestions.slice(0, 2),
  suggestedQuestions.slice(2, 4),
  [suggestedQuestions[4]],
]

const isHeroMode = computed(() => currentMessages.value.length === 0 && !isSearching.value)

const scrollToBottom = () => {
  messageStreamRef.value?.scrollToBottom?.()
}

const handleCreateSession = () => {
  createNewSession()
  cancelTitleEdit()
  inputQuery.value = ''
  nextTick(scrollToBottom)
}

const handleSelectSession = (sessionId) => {
  selectSession(sessionId)
  cancelTitleEdit()
  nextTick(scrollToBottom)
}

const useSuggestion = (question) => {
  inputQuery.value = question
}

const askFollowupQuestion = async (question) => {
  if (!question || isSearching.value) return
  inputQuery.value = question
  await nextTick()
  await handleSearch()
}

const answerClarification = async (value) => {
  if (!value || isSearching.value) return
  nextMessageIsClarificationChoice.value = true
  await sendClarificationDirectly(value)
}

const handleCustomizeClarification = async ({ value }) => {
  if (!value || isSearching.value) return
  nextMessageIsClarificationChoice.value = true
  await sendClarificationDirectly(value)
}

const startTitleEdit = async () => {
  titleDraft.value = currentSession.value?.summary || 'New conversation'
  isEditingTitle.value = true
  await nextTick()
  titleInputRef.value?.focus?.()
}

const cancelTitleEdit = () => {
  isEditingTitle.value = false
  titleDraft.value = ''
}

const commitTitleEdit = () => {
  if (!isEditingTitle.value) return

  const nextTitle = titleDraft.value.trim()
  if (!nextTitle) {
    titleDraft.value = currentSession.value?.summary || 'New conversation'
    return
  }

  if (currentSession.value) {
    updateSessionTitle(currentSession.value.id, nextTitle)
  }

  cancelTitleEdit()
}

const retryAssistantQuery = async (sessionId, query) => {
  if (!query || isSearching.value) return
  activeSessionId.value = sessionId
  inputQuery.value = query
  await handleSearch()
}

const openRoutingIntents = (intents) => {
  openRoutingIntentsUtil(intents, router)
}

const openAiContextTable = (table, focus) => {
  openAiContextTableUtil(table, focus, router)
}

const sendClarificationDirectly = async (query) => {
  if (!query || isSearching.value) return

  const session = currentSession.value || createNewSession()
  const sessionId = session.id
  const clarificationChoice = nextMessageIsClarificationChoice.value
  nextMessageIsClarificationChoice.value = false
  appendMessageToSession(sessionId, { role: 'user', content: query, clarificationChoice })

  isSearching.value = true
  await nextTick(scrollToBottom)

  try {
    const activeSession = sessions.value.find((item) => item.id === sessionId)
    const messages = (activeSession?.messages || []).map((message) => ({
        role: message.role,
        content: message.content,
        clarification_choice: Boolean(message.clarificationChoice),
      }))
    const assistantMsg = await sendStreamMessage(messages, { sessionId })
    appendMessageToSession(sessionId, assistantMsg)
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

const handleSearch = async () => {
  const query = inputQuery.value.trim()
  if (!query || isSearching.value) return

  const session = currentSession.value || createNewSession()
  const sessionId = session.id
  const clarificationChoice = nextMessageIsClarificationChoice.value
  nextMessageIsClarificationChoice.value = false
  appendMessageToSession(sessionId, { role: 'user', content: query, clarificationChoice })
  if (!clarificationChoice) {
    updateSessionSummary(sessionId, query)
  }

  inputQuery.value = ''
  isSearching.value = true
  await nextTick(scrollToBottom)

  try {
    const activeSession = sessions.value.find((item) => item.id === sessionId)
    const messages = (activeSession?.messages || []).map((message) => ({
        role: message.role,
        content: message.content,
        clarification_choice: Boolean(message.clarificationChoice),
      }))
    const assistantMsg = await sendStreamMessage(messages, { sessionId })
    appendMessageToSession(sessionId, assistantMsg)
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
  min-height: calc(100vh - 50px);
  background: var(--ui-bg);
  color: var(--ui-text);
  font-family: var(--ui-font);
}

.assistant-shell {
  display: grid;
  grid-template-columns: 276px minmax(0, 1fr);
  height: calc(100vh - 50px);
  overflow: hidden;
  background: var(--ui-bg);
}

.assistant-workspace {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  background: var(--ui-bg);
}

.assistant-workspace.is-hero-mode {
  justify-content: center;
}

.assistant-hero {
  display: grid;
  min-height: 100%;
  align-items: center;
  justify-items: center;
  padding: 28px 28px 64px;
  background: var(--ui-bg);
}

.hero-composer-wrap {
  width: min(860px, 100%);
}

.hero-suggestions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 24px;
  width: 100%;
}

.hero-suggestion-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  width: 100%;
}

.hero-suggestion-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 42px;
  width: 100%;
  min-width: 0;
  padding: 8px 8px;
  border: 1px solid #d9e1e3;
  border-radius: 999px;
  background: var(--ui-bg);
  color: var(--ui-text);
  cursor: pointer;
  font: inherit;
  font-size: 0.86rem;
  font-weight: 700;
  line-height: 1.35;
  justify-content: center;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  transition: border-color 0.18s ease, background 0.18s ease, transform 0.18s ease;
}

.hero-suggestion-chip--full {
  grid-column: 1 / -1;
}

.hero-suggestion-chip:hover {
  transform: translateY(-1px);
  border-color: var(--ui-primary);
  background: #f4fbfa;
}

.workspace-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 18px 28px;
  border-bottom: 1px solid #d9e1e3;
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(10px);
}

.workspace-eyebrow {
  color: var(--ui-text-soft);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.workspace-title-wrap {
  min-width: 0;
}

.workspace-title-row,
.workspace-title-edit-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.workspace-title {
  overflow: hidden;
  max-width: 72vw;
  margin: 2px 0 0;
  color: #101815;
  font-size: clamp(1.1rem, 2vw, 1.55rem);
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: text;
}

.workspace-title-edit {
  color: var(--ui-text-soft);
}

.workspace-title-input {
  min-width: min(520px, 60vw);
  margin-top: 2px;
  padding: 0;
  border-radius: 0;
  background: transparent;
}

.workspace-title-input :deep(.q-field__control),
.workspace-title-input :deep(.q-field__native),
.workspace-title-input :deep(input) {
  min-height: unset;
  padding: 0;
  font-size: clamp(1.1rem, 2vw, 1.55rem);
  font-weight: 700;
  line-height: 1.2;
  color: #101815;
}

.workspace-title-input :deep(.q-field__native) {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.workspace-title-save,
.workspace-title-cancel {
  color: var(--ui-text-soft);
}

.workspace-status {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  padding: 8px 12px;
  border: 1px solid #d9e1e3;
  border-radius: 999px;
  background: var(--ui-bg);
  color: #374151;
  font-size: 0.86rem;
  white-space: nowrap;
}

.status-dot {
  width: 9px;
  height: 9px;
  border-radius: 999px;
  background: var(--ui-primary);
  box-shadow: 0 0 0 5px rgba(20, 124, 130, 0.09);
}

.status-dot.busy {
  animation: status-pulse 1.2s infinite ease-in-out;
}

.composer-dock {
  padding: 12px max(28px, calc((100% - 980px) / 2)) 22px;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0), #ffffff 24%);
}

@keyframes status-pulse {
  0%,
  100% {
    transform: scale(1);
    opacity: 1;
  }
  50% {
    transform: scale(1.12);
    opacity: 0.64;
  }
}

@media (max-width: 780px) {
  .assistant-shell {
    grid-template-columns: 1fr;
    grid-template-rows: auto minmax(0, 1fr);
  }

  .assistant-workspace {
    min-height: 0;
  }

  .assistant-hero {
    padding: 18px 16px 40px;
  }

  .hero-suggestions {
    margin-top: 18px;
  }

  .hero-suggestion-row {
    gap: 6px;
  }

  .hero-suggestion-chip {
    padding: 8px 8px;
    font-size: 0.8rem;
  }

  .workspace-header {
    align-items: flex-start;
    padding: 14px 16px;
  }

  .workspace-title-input {
    min-width: 0;
    width: 100%;
  }

  .workspace-title {
    max-width: calc(100vw - 150px);
  }

  .composer-dock {
    padding: 10px 16px 14px;
  }
}
</style>
