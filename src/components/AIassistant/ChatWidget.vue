<template>
  <div class="chat-widget-wrapper">
    <div
      class="chat-ball-container"
      :style="containerStyle"
      v-show="!isOpen"
    >
      <div
        class="floating-btn-wrapper"
        @mousedown="startDrag"
      >
        <div class="marble-ball">
          <div class="fluid-overlay"></div>
          <div class="bot-icon-container">
            <q-icon name="smart_toy" size="32px" class="bot-icon" />
          </div>
          <div class="reflection"></div>
        </div>
      </div>
    </div>

    <div v-show="isOpen" class="ai-assistant">
      <div class="header">
        <h3>AI Assistant</h3>
        <div class="row items-center q-gutter-x-xs">
          <button class="expand-btn" @click="goToAssistant">
            <q-tooltip>Open Full Page</q-tooltip>
            <q-icon name="open_in_full" size="18px" />
          </button>
          <button class="close-btn" @click="isOpen = false">
            <q-icon name="close" size="20px" />
          </button>
        </div>
      </div>

      <div class="chat-container" ref="chatScrollContainer">
        <div
          v-for="(msg, index) in messages"
          :key="index"
          :class="['message-row', msg.role === 'user' ? 'user' : 'ai']"
        >
          <div v-if="msg.role !== 'user'" class="avatar">
            <q-icon name="smart_toy" size="20px" />
          </div>

          <div class="bubble">
            <template v-for="(part, pIdx) in (msg.parts || parseMessageContent(msg.content))" :key="pIdx">
              <div v-if="part.type === 'text'" v-html="formatMessage(part.content)"></div>

              <div v-else-if="part.type === 'sql'" class="sql-block q-mt-sm">
                <pre class="bg-grey-2 q-pa-sm rounded-borders text-caption" style="overflow-x: auto; margin: 0; margin-bottom: 8px;">
                  <code>{{ part.content }}</code>
                </pre>

                <div v-if="part.loading" class="row items-center q-gutter-x-sm text-grey-7 q-pa-sm">
                  <q-spinner size="20px" />
                  <span>Executing database query...</span>
                </div>

                <div v-if="part.error" class="text-negative text-caption q-pa-sm rounded-borders bg-red-1" style="border: 1px solid #ffcdd2;">
                  <q-icon name="error" /> {{ part.error }}
                </div>

                <div v-if="part.data" class="sql-result-table q-mt-sm bg-white rounded-borders overflow-hidden">
                  <q-table
                    dense
                    flat
                    bordered
                    :rows="part.data.rows"
                    :columns="part.data.columns.map(c => ({ name: c, label: c, field: c, sortable: true, align: 'left' }))"
                    :rows-per-page-options="[5, 10, 20]"
                    class="text-caption"
                    style="max-height: 280px;"
                  />
                </div>
              </div>

              <div v-else-if="part.type === 'json' && part.intents" class="routing-intent-block q-mt-sm">
                <div class="q-pa-sm bg-green-1 rounded-borders" style="border: 1px solid #a2d149;">
                  <div class="text-caption text-weight-bold text-green-9 q-mb-sm">
                    <q-icon name="find_in_page" size="16px" class="q-mr-xs" />
                    Found relevant databases:
                  </div>
                  <div v-for="(intent, iIdx) in part.intents" :key="iIdx" class="q-mb-xs text-caption">
                    • <span class="text-weight-bold">{{ String(intent.route).toUpperCase() }}</span>
                    (Search: <i>"{{ intent.search }}"</i>)
                  </div>
                  <div class="q-mt-sm">
                    <q-btn
                      size="sm"
                      color="primary"
                      icon="open_in_new"
                      :label="`Open ${part.intents.length} Page(s)`"
                      @click="openRoutingIntents(part.intents)"
                    />
                  </div>
                </div>
              </div>
            </template>
          </div>

          <div v-if="msg.role === 'user'" class="avatar user-avatar">
            <q-icon name="person" size="20px" />
          </div>
        </div>

        <div v-if="isLoading" class="message-row ai">
          <div class="avatar">
            <q-icon name="smart_toy" size="20px" />
          </div>
          <div class="bubble loading-bubble">
            <q-spinner-dots size="20px" />
          </div>
        </div>
      </div>

      <div class="input-area">
        <input
          v-model="newMessage"
          type="text"
          placeholder="Type a message..."
          :disabled="isLoading"
          @keyup.enter="sendMessage"
        />
        <button class="send-btn" :disabled="isLoading || !newMessage.trim()" @click="sendMessage">Send</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, nextTick, markRaw } from 'vue'
import { useRouter } from 'vue-router'
import { sendAiChatMessage, executeAiSql } from 'src/api/api.js'

type SqlResult = {
  columns: string[];
  rows: Record<string, unknown>[];
}

type MessagePart =
  | { type: 'text'; content: string }
  | { type: 'json'; content: string; intents: Array<{ route: string; search: string }> }
  | { type: 'sql'; content: string; loading?: boolean; data?: SqlResult | null; error?: string | null }

interface Message {
  role: 'user' | 'assistant';
  content: string;
  parts?: MessagePart[];
}

const isOpen = ref(false)
const newMessage = ref('')
const isLoading = ref(false)
const chatScrollContainer = ref<HTMLElement | null>(null)
const router = useRouter()

const goToAssistant = () => {
  isOpen.value = false
  router.push('/assistant')
}

const messages = ref<Message[]>([
  {
    role: 'assistant',
    content: 'Hello! Welcome to the RNA Pesticide Database. How can I assist you today?'
  }
])

const hasMoved = ref(false)
const position = ref({ x: window.innerWidth - 80, y: window.innerHeight - 80 })
const isDragging = ref(false)
const dragOffset = ref({ x: 0, y: 0 })
const startMousePos = ref({ x: 0, y: 0 })

const containerStyle = computed(() => ({
  left: `${position.value.x}px`,
  top: `${position.value.y}px`,
  transition: isDragging.value ? 'none' : 'all 0.3s cubic-bezier(0.175, 0.885, 0.32, 1.275)'
}))

const startDrag = (e: MouseEvent) => {
  if (isOpen.value) return
  isDragging.value = true
  startMousePos.value = { x: e.clientX, y: e.clientY }
  dragOffset.value = {
    x: e.clientX - position.value.x,
    y: e.clientY - position.value.y
  }
  window.addEventListener('mousemove', onDrag)
  window.addEventListener('mouseup', stopDrag)
}

const onDrag = (e: MouseEvent) => {
  if (!isDragging.value) return
  hasMoved.value = true

  const padding = 20
  let newX = e.clientX - dragOffset.value.x
  let newY = e.clientY - dragOffset.value.y
  newX = Math.max(padding, Math.min(newX, window.innerWidth - 60 - padding))
  newY = Math.max(padding, Math.min(newY, window.innerHeight - 60 - padding))
  position.value = { x: newX, y: newY }
}

const stopDrag = (e: MouseEvent) => {
  if (isDragging.value) {
    const moveDist = Math.sqrt(
      Math.pow(e.clientX - startMousePos.value.x, 2) + Math.pow(e.clientY - startMousePos.value.y, 2)
    )
    if (moveDist < 5) {
      isOpen.value = true
      scrollToBottom()
    }
  }

  isDragging.value = false
  window.removeEventListener('mousemove', onDrag)
  window.removeEventListener('mouseup', stopDrag)
}

const handleResize = () => {
  if (!hasMoved.value) {
    position.value = { x: window.innerWidth - 80, y: window.innerHeight - 80 }
    return
  }
  position.value.x = Math.min(position.value.x, window.innerWidth - 80)
  position.value.y = Math.min(position.value.y, window.innerHeight - 80)
}

onMounted(() => window.addEventListener('resize', handleResize))
onUnmounted(() => window.removeEventListener('resize', handleResize))

const formatMessage = (text: string) => text.replace(/\n/g, '<br>')

const parseMessageContent = (content: string): MessagePart[] => {
  if (!content) return []
  const parts: MessagePart[] = []
  const regex = /```(sql|json)\s*\n([\s\S]*?)\n\s*```/gi
  let lastIndex = 0
  let match: RegExpExecArray | null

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

const executeSqlParts = async (parts: MessagePart[]) => {
  for (const part of parts) {
    if (part.type !== 'sql') continue
    part.loading = true
    part.error = null
    part.data = null
    await scrollToBottom()
    try {
      const result = await executeAiSql(part.content)
      part.data = markRaw(result)
    } catch (e: any) {
      part.error = 'Failed to execute query: ' + (e?.response?.data?.error || e?.message || 'Unknown error')
    } finally {
      part.loading = false
      await scrollToBottom()
    }
  }
}

const openRoutingIntents = (intents: Array<{ route: string; search: string }>) => {
  intents.forEach((intent) => {
    let route = intent.route
    if (route === 'others' || route === 'potential-target') {
      route = 'potential-target-genes'
    }
    const url = `/${route}?search=${encodeURIComponent(intent.search)}`
    window.open(url, '_blank')
  })
}

const scrollToBottom = async () => {
  await nextTick()
  if (chatScrollContainer.value) {
    chatScrollContainer.value.scrollTop = chatScrollContainer.value.scrollHeight
  }
}

const sendMessage = async () => {
  const text = newMessage.value.trim()
  if (!text || isLoading.value) return

  messages.value.push({ role: 'user', content: text })
  newMessage.value = ''
  isLoading.value = true
  await scrollToBottom()

  try {
    const response = await sendAiChatMessage(
      messages.value.map((m) => ({ role: m.role, content: m.content }))
    )

    if (!response?.choices?.length && !response?.content) {
      throw new Error('Invalid response from server')
    }

    const content = response.content || response.choices[0].message.content
    const parts = buildAssistantParts(response, content)
    messages.value.push({
      role: 'assistant',
      content,
      parts
    })

    await scrollToBottom()
    await executeSqlParts(parts)
  } catch (error) {
    console.error('AI Chat Error:', error)
    messages.value.push({
      role: 'assistant',
      content: 'Sorry, I encountered an error. Please make sure the backend is running and the API key is configured.'
    })
  } finally {
    isLoading.value = false
    await scrollToBottom()
  }
}

const buildAssistantParts = (response: any, content: string): MessagePart[] => {
  if (response?.mode === 'sql_result') {
    const parts: MessagePart[] = []
    if (content) {
      parts.push({ type: 'text', content })
    }
    if (response.sql_query) {
      parts.push({
        type: 'sql',
        content: response.sql_query,
        loading: false,
        error: null,
        data: markRaw(response.sql_result)
      })
    }
    return parts
  }

  if (response?.mode === 'sql_error') {
    const parts: MessagePart[] = []
    if (content) {
      parts.push({ type: 'text', content })
    }
    if (response.sql_query) {
      parts.push({
        type: 'sql',
        content: response.sql_query,
        loading: false,
        data: null,
        error: response.sql_error || 'SQL execution failed'
      })
    }
    return parts
  }

  return parseMessageContent(content)
}
</script>

<style scoped>
.chat-ball-container {
  position: fixed;
  z-index: 2000;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  pointer-events: auto;
}

.floating-btn-wrapper {
  cursor: grab;
  user-select: none;
}

.floating-btn-wrapper:active {
  cursor: grabbing;
}

.marble-ball {
  width: 62px;
  height: 62px;
  background: radial-gradient(circle at 30% 30%, #a2d149, #4a7c2c);
  border-radius: 50%;
  position: relative;
  overflow: hidden;
  box-shadow:
    0 10px 20px rgba(0, 0, 0, 0.15),
    inset 0 -5px 15px rgba(0, 0, 0, 0.2),
    inset 0 5px 10px rgba(255, 255, 255, 0.4);
  display: flex;
  justify-content: center;
  align-items: center;
  transition: transform 0.3s, background 0.3s;
  animation: float-anim 3s ease-in-out infinite;
}

.fluid-overlay {
  position: absolute;
  top: -50%;
  left: -50%;
  width: 200%;
  height: 200%;
  background: radial-gradient(circle at center, transparent 30%, rgba(234, 255, 208, 0.3) 60%, transparent 70%);
  animation: rotate-fluid 10s linear infinite;
  filter: blur(8px);
}

.bot-icon-container {
  z-index: 2;
  display: flex;
  justify-content: center;
  align-items: center;
  filter: drop-shadow(0 0 5px rgba(255, 255, 255, 0.6));
}

.bot-icon {
  color: rgba(255, 255, 255, 0.95);
}

.reflection {
  position: absolute;
  top: 10%;
  left: 15%;
  width: 40%;
  height: 25%;
  background: linear-gradient(to bottom, rgba(255, 255, 255, 0.5), transparent);
  border-radius: 50%;
  transform: rotate(-25deg);
  z-index: 3;
}

.marble-ball:hover {
  transform: scale(1.1);
  background: radial-gradient(circle at 30% 30%, #b8e26d, #5a9638);
}

@keyframes rotate-fluid {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}

@keyframes float-anim {
  0%,
  100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(-8px);
  }
}

.ai-assistant {
  position: fixed;
  bottom: 20px;
  right: 20px;
  width: 380px;
  max-width: 90vw;
  background-color: #f0f7f0;
  border-radius: 14px;
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.12);
  font-size: 0.9em;
  font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  z-index: 2001;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  background-color: white;
  border-bottom: 2px solid #e1f2d1;
}

.header h3 {
  margin: 0;
  font-size: 1.25rem;
  color: #4a7c2c;
  font-weight: 700;
}

.header .close-btn,
.header .expand-btn {
  background: transparent;
  border: none;
  cursor: pointer;
  transition: color 0.2s;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 4px;
}

.header .close-btn {
  color: #8dbb69;
}

.header .expand-btn {
  color: #a2d149;
}

.header .close-btn:hover {
  color: #4a7c2c;
}

.header .expand-btn:hover {
  color: #5a9638;
}

.chat-container {
  height: 380px;
  overflow-y: auto;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.message-row {
  display: flex;
  gap: 10px;
  max-width: 88%;
}

.message-row.ai {
  align-self: flex-start;
}

.message-row.user {
  align-self: flex-end;
  justify-content: flex-end;
}

.avatar {
  width: 32px;
  height: 32px;
  background-color: #5a9638;
  color: white;
  border-radius: 50%;
  display: flex;
  justify-content: center;
  align-items: center;
  flex-shrink: 0;
}

.bubble {
  padding: 10px 14px;
  border-radius: 14px;
  line-height: 1.5;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
}

.message-row.ai .bubble {
  background-color: white;
  color: #2c4a1b;
  border: 1px solid #e1f2d1;
}

.message-row.user .bubble {
  background-color: #5a9638;
  color: white;
}

.loading-bubble {
  min-width: 60px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.input-area {
  display: flex;
  padding: 14px;
  background-color: white;
  border-top: 1px solid #e1f2d1;
  gap: 10px;
}

.input-area input {
  flex: 1;
  padding: 10px 16px;
  border: 2px solid #e1f2d1;
  border-radius: 25px;
  outline: none;
  transition: border-color 0.3s;
}

.input-area input:focus {
  border-color: #a2d149;
}

.send-btn {
  padding: 8px 20px;
  background-color: #5a9638;
  color: white;
  border: none;
  border-radius: 25px;
  cursor: pointer;
  font-weight: 600;
  transition: background-color 0.2s, transform 0.1s;
}

.send-btn:hover {
  background-color: #4a7c2c;
  transform: translateY(-1px);
}
</style>
