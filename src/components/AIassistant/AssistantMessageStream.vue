<template>
  <div ref="scrollContainer" class="message-stream">
    <section v-if="messages.length === 0" class="assistant-empty">
      <div class="empty-badge">
        <q-icon name="smart_toy" size="22px" />
      </div>
      <h1>Ask about the RNA pesticide database</h1>
      <p>Query RNAi concepts, database coverage, SQL-backed records, and matching table views.</p>
      <div class="suggestion-grid">
        <button
          v-for="item in suggestions"
          :key="item"
          type="button"
          class="suggestion-chip"
          @click="$emit('use-suggestion', item)"
        >
          {{ item }}
        </button>
      </div>
    </section>

    <template v-for="(msg, index) in messages" :key="`${activeSessionId}-${index}`">
      <article v-if="msg.role === 'user'" class="message-turn user-turn">
        <div class="user-bubble">{{ msg.content }}</div>
      </article>

      <article v-else class="message-turn assistant-turn">
        <div class="assistant-avatar">
          <q-icon name="smart_toy" size="18px" />
        </div>
          <div class="assistant-content">
          <div class="assistant-label">Assistant</div>
          <div v-if="msg.streamSummary" class="stream-status-bar stream-status-complete">
            <span class="status-pulse-dot complete"></span>
            <span class="stream-status-text">{{ msg.streamSummary }}</span>
          </div>

          <div v-if="msg.error" class="assistant-error-card">
            <div class="assistant-error-text">{{ msg.content || errorMessage }}</div>
            <q-btn
              dense
              unelevated
              color="primary"
              icon="refresh"
              label="Retry"
              class="assistant-error-retry"
              @click="$emit('retry', activeSessionId, msg.retryQuery || '')"
            />
          </div>

          <template v-if="msg.parts?.length">
            <template v-for="(part, pIdx) in msg.parts" :key="pIdx">
              <div v-if="part.type === 'text'" class="answer-text">{{ part.content }}</div>

              <div v-else-if="part.type === 'sql'" class="assistant-card sql-card">
                <div class="card-title-row">
                  <span>Generated SQL</span>
                </div>

                <details class="sql-code-toggle">
                  <summary>
                    <q-icon name="code" size="16px" />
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
                    :columns="tableColumns(part.data.columns)"
                    :rows-per-page-options="[5, 10, 20]"
                    class="text-caption"
                  />
                </div>
              </div>
  
              <div v-else-if="part.type === 'json' && part.intents" class="assistant-card intent-card">
                <div class="card-title-row">
                  <span>Relevant databases</span>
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
                  @click="$emit('open-routing-intents', part.intents)"
                />
              </div>
            </template>
          </template>

          <MarkdownAnswer
            v-else-if="msg.markdown"
            :content="msg.markdown"
            class="answer-markdown"
          />

          <template v-else v-for="(part, pIdx) in parseMessageContent(msg.content)" :key="pIdx">
            <div v-if="part.type === 'text'" class="answer-text">{{ part.content }}</div>

            <div v-else-if="part.type === 'sql'" class="assistant-card sql-card">
              <div class="card-title-row">
                <span>Generated SQL</span>
              </div>

              <details class="sql-code-toggle">
                <summary>
                  <q-icon name="code" size="16px" />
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
                  :columns="tableColumns(part.data.columns)"
                  :rows-per-page-options="[5, 10, 20]"
                  class="text-caption"
                />
              </div>
            </div>

            <div v-else-if="part.type === 'json' && part.intents" class="assistant-card intent-card">
              <div class="card-title-row">
                <span>Relevant databases</span>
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
                @click="$emit('open-routing-intents', part.intents)"
              />
            </div>
          </template>

          <div v-if="msg.aiNavigation?.length" class="assistant-card ai-browser-card">
            <div class="card-title-row">
              <span>Open results in browser</span>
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
                @click="$emit('open-ai-context-table', item.table, msg.searchableFocus || [])"
              />
            </div>
          </div>

          <div v-if="msg.followupQuestions?.length" class="followup-block">
            <button
              v-for="question in msg.followupQuestions"
              :key="question"
              type="button"
              class="followup-chip"
              :disabled="loading"
              @click="$emit('ask-followup', question)"
            >
              <q-icon name="question_answer" size="14px" />
              <span>{{ question }}</span>
            </button>
          </div>

          <div v-if="msg.suggestionGroups?.length" class="clarification-suggestions">
            <div class="suggestion-groups-row">
              <div v-for="group in msg.suggestionGroups" :key="group.label" class="suggestion-group">
                <div class="suggestion-group-label">{{ group.label }}</div>
                <div class="suggestion-group-chips">
                  <button
                    v-for="s in group.suggestions"
                    :key="s"
                    type="button"
                    class="clarification-chip"
                    :disabled="loading"
                    @click="$emit('answer-clarification', s)"
                  >
                    {{ s }}
                  </button>
                  <button
                    v-if="customizingGroup !== group.label"
                    type="button"
                    class="clarification-chip customize-chip"
                    :disabled="loading"
                    @click="startCustomize(group.label)"
                  >
                    Customize
                  </button>
                  <div v-else class="customize-input-row">
                    <input
                      ref="customizeInputRef"
                      v-model="customQuery"
                      class="customize-input"
                      placeholder="Type your answer..."
                      :disabled="loading"
                      @keyup.enter="submitCustom(group.label)"
                    />
                    <button
                      type="button"
                      class="customize-submit-btn"
                      :disabled="loading || !customQuery.trim()"
                      @click="submitCustom(group.label)"
                    >
                      Submit
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div v-else-if="msg.clarificationOptions?.length" class="clarification-block">
            <button
              v-for="option in msg.clarificationOptions"
              :key="option.value"
              type="button"
              class="clarification-chip"
              :disabled="loading"
              @click="$emit('answer-clarification', option.value)"
            >
              {{ option.label }}
            </button>
          </div>

          <div v-if="msg.correctionCandidates?.length" class="clarification-block">
            <button
              v-for="candidate in msg.correctionCandidates"
              :key="candidate.value"
              type="button"
              class="clarification-chip"
              :disabled="loading"
              @click="$emit('ask-followup', candidate.value)"
            >
              {{ candidate.label }}
            </button>
          </div>
        </div>
      </article>
    </template>

    <article v-if="showStreamingCard" class="message-turn assistant-turn streaming-turn">
      <div class="assistant-avatar">
        <q-icon name="smart_toy" size="18px" />
      </div>
      <div class="assistant-content">
        <div class="assistant-label">Assistant</div>
        <div class="streaming-card">
          <div class="stream-status-bar" :class="{ 'has-error': streamStatus?.error }">
            <span class="status-pulse-dot"></span>
            <span class="stream-status-text">{{ streamingSummary }}</span>
          </div>
          <div v-if="streamingPreview" class="stream-preview">{{ streamingPreview }}</div>
        </div>
      </div>
    </article>

    <article v-if="loading && !showStreamingCard" class="message-turn assistant-turn loading-turn">
      <div class="assistant-avatar">
        <q-icon name="smart_toy" size="18px" />
      </div>
      <div class="assistant-content">
        <div class="assistant-label">Assistant</div>
        <div class="thinking-row">
          <q-spinner-dots size="26px" color="primary" />
        </div>
      </div>
    </article>
  </div>
</template>

<script setup>
import { computed, ref, nextTick } from 'vue'
import MarkdownAnswer from 'src/components/AIassistant/MarkdownAnswer.vue'
import { parseMessageContent } from 'src/components/AIassistant/assistantResponseAdapter.js'

const props = defineProps({
  messages: {
    type: Array,
    required: true,
  },
  activeSessionId: {
    type: String,
    default: null,
  },
  loading: {
    type: Boolean,
    default: false,
  },
  suggestions: {
    type: Array,
    required: true,
  },
  errorMessage: {
    type: String,
    required: true,
  },
  isStreaming: {
    type: Boolean,
    default: false,
  },
  activeStreamingSessionId: {
    type: String,
    default: '',
  },
  streamStatus: {
    type: Object,
    default: () => ({}),
  },
  streamedContent: {
    type: String,
    default: '',
  },
})

const emit = defineEmits(['use-suggestion', 'retry', 'open-routing-intents', 'open-ai-context-table', 'ask-followup', 'answer-clarification', 'customize-clarification'])

const scrollContainer = ref(null)
const customizingGroup = ref(null)
const customQuery = ref('')
const customizeInputRef = ref(null)

const showStreamingCard = computed(() => (
  props.loading &&
  props.isStreaming &&
  props.activeStreamingSessionId &&
  props.activeStreamingSessionId === props.activeSessionId
))

const streamingSummary = computed(() => {
  const summary = String(props.streamStatus?.summary || '').trim()
  if (summary) return summary
  const phase = String(props.streamStatus?.phase || '').trim()
  const detail = String(props.streamStatus?.detail || '').trim()
  if (phase && detail) return `${phase} · ${detail}`
  return phase || detail || 'Working on your answer'
})

const streamingPreview = computed(() => {
  const preview = String(props.streamStatus?.preview || props.streamedContent || '').trim()
  return preview.slice(-800)
})

const startCustomize = (label) => {
  customizingGroup.value = label
  customQuery.value = ''
  nextTick(() => {
    customizeInputRef.value?.focus?.()
  })
}

const submitCustom = (label) => {
  const value = customQuery.value.trim()
  if (!value) return
  emit('customize-clarification', { value, groupLabel: label })
  customizingGroup.value = null
  customQuery.value = ''
}

const tableColumns = (columns = []) => columns.map((column) => ({
  name: column,
  label: column,
  field: column,
  sortable: true,
  align: 'left',
}))

const scrollToBottom = () => {
  if (!scrollContainer.value) return
  scrollContainer.value.scrollTop = scrollContainer.value.scrollHeight
}

defineExpose({ scrollToBottom })
</script>

<style scoped>
.message-stream {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 22px;
  overflow-y: auto;
  padding: 28px max(28px, calc((100% - 980px) / 2)) 18px;
  scrollbar-gutter: stable;
}

.assistant-empty {
  display: grid;
  place-items: center;
  align-content: center;
  min-height: 100%;
  text-align: center;
}

.empty-badge,
.assistant-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #1b5e20;
  background: #e7efe7;
}

.empty-badge {
  width: 48px;
  height: 48px;
  border-radius: 16px;
  margin-bottom: 18px;
}

.assistant-empty h1 {
  margin: 0;
  color: #101815;
  font-size: clamp(1.7rem, 3vw, 2.55rem);
  font-weight: 800;
  letter-spacing: -0.04em;
}

.assistant-empty p {
  max-width: 560px;
  margin: 12px 0 24px;
  color: #6b7280;
  font-size: 1rem;
  line-height: 1.7;
}

.suggestion-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  width: min(720px, 100%);
}

.suggestion-chip {
  min-height: 54px;
  padding: 12px 14px;
  border: 1px solid #dde5dd;
  border-radius: 16px;
  background: #ffffff;
  color: #26332a;
  cursor: pointer;
  font-size: 0.92rem;
  line-height: 1.45;
  text-align: left;
  transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease;
}

.suggestion-chip:hover {
  transform: translateY(-1px);
  border-color: #bfd2bf;
  background: #f8faf8;
}

.message-turn {
  display: flex;
  width: min(980px, 100%);
}

.user-turn {
  justify-content: flex-end;
  margin-left: auto;
}

.user-bubble {
  max-width: min(720px, 78%);
  padding: 12px 16px;
  border-radius: 18px 18px 4px 18px;
  background: #1f6f3f;
  color: #ffffff;
  line-height: 1.65;
  white-space: pre-wrap;
}

.assistant-turn {
  align-items: flex-start;
  gap: 12px;
}

.assistant-avatar {
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  border-radius: 12px;
}

.assistant-content {
  display: grid;
  min-width: 0;
  flex: 1;
  gap: 12px;
}

.assistant-label {
  color: #6b7280;
  font-size: 0.78rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.answer-text {
  color: #111827;
  font-size: 0.98rem;
  line-height: 1.78;
  white-space: pre-wrap;
  word-break: break-word;
}

.assistant-error-card,
.assistant-card {
  border: 1px solid #e4e9e3;
  border-radius: 18px;
  background: #ffffff;
  padding: 14px;
}

.assistant-error-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  border-color: #f2c7c7;
  background: #fff8f8;
}

.assistant-error-text {
  color: #7f1d1d;
  font-weight: 650;
  line-height: 1.6;
}

.assistant-error-retry {
  flex-shrink: 0;
}

.card-title-row {
  color: #111827;
  font-size: 0.9rem;
  font-weight: 800;
  margin-bottom: 10px;
}

.sql-code-toggle {
  margin-bottom: 12px;
}

.sql-code-toggle summary {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #334155;
  cursor: pointer;
  font-size: 0.88rem;
  font-weight: 700;
}

.sql-code-pre {
  margin: 10px 0 0;
  padding: 12px;
  overflow-x: auto;
  border-radius: 12px;
  background: #f2f4f2;
  color: #111827;
  font-size: 0.84rem;
}

.card-loading,
.card-error,
.thinking-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.card-loading,
.card-error {
  padding: 10px 12px;
  border-radius: 12px;
  font-size: 0.9rem;
}

.card-loading {
  background: #f5faf5;
  color: #38523b;
}

.card-error {
  background: #fff5f5;
  color: #b3261e;
}

.sql-result-table {
  overflow: hidden;
  max-height: 320px;
  border-radius: 12px;
  background: #ffffff;
}

.intent-list {
  display: grid;
  gap: 8px;
  margin: 10px 0 14px;
}

.intent-item {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #1f2937;
  font-size: 0.92rem;
}

.intent-route {
  color: #1b5e20;
  font-weight: 800;
}

.intent-search {
  color: #4b5563;
}

.ai-browser-action-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.followup-block {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.clarification-block {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.followup-chip {
  display: inline-flex;
  align-items: center;
  max-width: min(100%, 620px);
  gap: 7px;
  padding: 9px 11px;
  border: 1px solid #d9e4d9;
  border-radius: 999px;
  background: #ffffff;
  color: #25412d;
  cursor: pointer;
  font-size: 0.86rem;
  line-height: 1.35;
  text-align: left;
  transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease;
}

.followup-chip:hover:not(:disabled) {
  transform: translateY(-1px);
  border-color: #abc8ad;
  background: #f7fbf7;
}

.followup-chip:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.clarification-chip {
  min-height: 36px;
  padding: 8px 13px;
  border: 1px solid #b8ceb9;
  border-radius: 999px;
  background: #eef7ee;
  color: #1f4f2b;
  cursor: pointer;
  font-size: 0.88rem;
  font-weight: 700;
  transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease;
}

.clarification-chip:hover:not(:disabled) {
  transform: translateY(-1px);
  border-color: #86ad88;
  background: #e2f0e2;
}

.clarification-suggestions {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.suggestion-groups-row {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
}

.suggestion-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.suggestion-group-label {
  font-size: 0.78rem;
  font-weight: 700;
  color: #2e7d32;
  letter-spacing: 0.02em;
}

.suggestion-group-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.customize-chip {
  border-style: dashed;
  border-color: #c4d8c5;
  color: #6b7280;
  font-weight: 400;
}

.customize-chip:hover:not(:disabled) {
  border-color: #86ad88;
  background: #f0f7f0;
  color: #374151;
}

.customize-input-row {
  display: flex;
  gap: 6px;
  align-items: center;
}

.customize-input {
  border: 1px solid #b8ceb9;
  border-radius: 999px;
  padding: 6px 14px;
  font-size: 0.86rem;
  outline: none;
  min-width: 140px;
  background: #fff;
  color: #111827;
  transition: border-color 0.18s ease;
}

.customize-input:focus {
  border-color: #2e7d32;
}

.customize-submit-btn {
  min-height: 36px;
  padding: 8px 13px;
  border: 1px solid #2e7d32;
  border-radius: 999px;
  background: #2e7d32;
  color: #fff;
  cursor: pointer;
  font-size: 0.86rem;
  font-weight: 700;
  transition: background 0.18s ease;
}

.customize-submit-btn:hover:not(:disabled) {
  background: #1b5e20;
}

.customize-submit-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.clarification-chip:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.streaming-card {
  overflow: hidden;
  width: min(760px, 100%);
  border: 1px solid #d9e1e3;
  border-radius: 16px;
  background: #ffffff;
}

.stream-status-bar {
  display: flex;
  align-items: center;
  gap: 9px;
  min-height: 40px;
  padding: 9px 13px;
  border-radius: 12px;
  background: #eef7f3;
  color: #245f63;
  font-size: 0.86rem;
  font-weight: 800;
  line-height: 1.25;
}

.streaming-card .stream-status-bar {
  border-radius: 16px 16px 0 0;
}

.stream-status-bar.has-error {
  background: #fff5f5;
  color: #9f1239;
}

.stream-status-complete {
  width: fit-content;
  max-width: 100%;
  min-height: 34px;
  padding: 7px 11px;
}

.stream-status-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-pulse-dot {
  width: 8px;
  height: 8px;
  flex: 0 0 8px;
  border-radius: 999px;
  background: #147c82;
  box-shadow: 0 0 0 5px rgba(20, 124, 130, 0.1);
  animation: stream-pulse 1.2s infinite ease-in-out;
}

.status-pulse-dot.complete {
  animation: none;
}

.stream-preview {
  max-height: 156px;
  overflow-y: auto;
  padding: 12px 14px 14px;
  color: #111827;
  font-size: 0.94rem;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
}

@keyframes stream-pulse {
  0%,
  100% {
    transform: scale(1);
    opacity: 1;
  }
  50% {
    transform: scale(1.24);
    opacity: 0.62;
  }
}

.thinking-row {
  width: fit-content;
  padding: 10px 14px;
  border: 1px solid #e4e9e3;
  border-radius: 16px;
  background: #ffffff;
  color: #4b5563;
}

@media (max-width: 780px) {
  .message-stream {
    padding: 22px 16px 16px;
  }

  .suggestion-grid {
    grid-template-columns: 1fr;
  }

  .user-bubble {
    max-width: 88%;
  }

  .stream-status-bar {
    min-height: 36px;
    padding: 8px 10px;
  }

  .stream-preview {
    max-height: 130px;
  }
}
</style>
