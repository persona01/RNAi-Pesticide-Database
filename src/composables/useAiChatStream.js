import { ref } from 'vue'
import { buildAssistantMessage } from '../components/AIassistant/assistantResponseAdapter.js'
import { AssistantSseParser } from '../contracts/sseParser.js'
import { workbenchHeaders } from '../api/workbench.js'

const BACKEND_CHAT_TIMEOUT_MS = 300_000

const parseTimeoutMs = (value) => {
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : BACKEND_CHAT_TIMEOUT_MS
}

const DEFAULT_TIMEOUT_MS = parseTimeoutMs(import.meta.env.VITE_AI_CHAT_TIMEOUT_MS)

export async function consumeSSEStream(reader, onEvent) {
  const decoder = new TextDecoder()
  const parser = new AssistantSseParser()

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    const text = decoder.decode(value, { stream: true })
    for (const event of parser.push(text)) onEvent(event)
  }

  const tail = decoder.decode()
  if (tail) {
    for (const event of parser.push(tail)) onEvent(event)
  }
  for (const event of parser.finish()) onEvent(event)
}

export function useAiChatStream() {
  const isStreaming = ref(false)
  const progress = ref({ status: '', detail: '' })
  const streamedContent = ref('')
  const activeStreamingSessionId = ref('')
  const streamStatus = ref({
    sessionId: '',
    phase: '',
    detail: '',
    tool: '',
    summary: '',
    preview: '',
    error: '',
    completed: false,
  })
  let activeController = null

  const buildSummary = (primary, secondary) => {
    const main = String(primary || '').trim()
    const detail = String(secondary || '').trim()
    if (main && detail) return `${main} · ${detail}`
    return main || detail
  }

  const updateStreamStatus = (patch) => {
    streamStatus.value = { ...streamStatus.value, ...patch }
  }

  const cancel = () => {
    activeController?.abort(new DOMException('Assistant request cancelled', 'AbortError'))
  }

  async function sendMessage(messages, { sessionId, onMessage, workbenchContext, reportFollowup, paperFollowup, sequenceContext, timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
    const streamSessionId = String(sessionId || '')
    activeController?.abort()
    const controller = new AbortController()
    activeController = controller
    const timeoutId = setTimeout(
      () => controller.abort(new DOMException('Assistant stream timed out', 'TimeoutError')),
      timeoutMs,
    )

    isStreaming.value = true
    activeStreamingSessionId.value = streamSessionId
    progress.value = { status: 'Sending...', detail: '' }
    streamedContent.value = ''
    streamStatus.value = {
      sessionId: streamSessionId,
      phase: 'Sending...',
      detail: '',
      tool: '',
      summary: 'Sending...',
      preview: '',
      error: '',
      completed: false,
    }

    try {
      const response = await fetch('/api/ai/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...((workbenchContext || reportFollowup || paperFollowup || sequenceContext) ? workbenchHeaders() : {}) },
        body: JSON.stringify({ messages, session_id: sessionId, ...(workbenchContext ? {
          workbench_context: { workspace_id: workbenchContext.workspace_id, report_id: workbenchContext.report_id },
        } : {}), ...(reportFollowup ? { report_followup: reportFollowup } : {}),
        ...(paperFollowup ? { paper_followup: paperFollowup } : {}),
        ...(sequenceContext ? { sequence_context: sequenceContext } : {}) }),
        signal: controller.signal,
      })
      if (!response.ok) throw new Error(`Stream request failed with HTTP ${response.status}`)
      if (!response.body) throw new Error('Stream response body is unavailable')

      let finalMessage = null
      let failure = null
      let lastUsefulSummary = ''

      await consumeSSEStream(response.body.getReader(), (envelope) => {
        const payload = envelope.payload
        switch (envelope.event) {
          case 'status':
            progress.value = { status: payload.status, detail: payload.detail }
            updateStreamStatus({
              phase: payload.status,
              detail: payload.detail,
              summary: buildSummary(payload.status, payload.detail),
              error: '',
            })
            break
          case 'tool_started':
            lastUsefulSummary = buildSummary(payload.tool, payload.summary)
            progress.value = { status: payload.tool, detail: payload.summary }
            updateStreamStatus({
              phase: payload.tool,
              detail: payload.summary,
              tool: payload.tool,
              summary: lastUsefulSummary,
              error: '',
            })
            break
          case 'content_delta':
            streamedContent.value += payload.content
            updateStreamStatus({ preview: streamedContent.value.slice(-800), error: '' })
            onMessage?.({ type: 'content', content: streamedContent.value })
            break
          case 'complete':
            finalMessage = buildAssistantMessage(payload)
            if (workbenchContext) finalMessage.metadata = payload.metadata || {}
            if (lastUsefulSummary) finalMessage.streamSummary = lastUsefulSummary
            updateStreamStatus({ completed: true })
            break
          case 'failed':
            failure = payload
            updateStreamStatus({
              phase: 'Error',
              detail: payload.message,
              summary: buildSummary('Error', payload.message),
              error: payload.message,
              completed: true,
            })
            break
        }
      })

      if (finalMessage) return finalMessage
      return {
        role: 'assistant',
        content: failure?.message || 'Assistant stream failed.',
        error: true,
        errorCode: failure?.code || 'STREAM_FAILURE',
        retryable: Boolean(failure?.retryable),
      }
    } catch (error) {
      const content = error?.name === 'AbortError'
        ? 'Assistant request was cancelled.'
        : error?.name === 'TimeoutError'
          ? 'Assistant request timed out.'
          : `Stream connection failed: ${error.message}`
      updateStreamStatus({
        phase: 'Error',
        detail: content,
        summary: buildSummary('Error', content),
        error: content,
        completed: true,
      })
      return { role: 'assistant', content, error: true }
    } finally {
      clearTimeout(timeoutId)
      if (activeController === controller) {
        activeController = null
        isStreaming.value = false
      }
    }
  }

  return {
    sendMessage,
    cancel,
    isStreaming,
    progress,
    streamedContent,
    streamStatus,
    activeStreamingSessionId,
  }
}
