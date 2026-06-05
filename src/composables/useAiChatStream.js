import { ref } from 'vue'
import { api } from 'src/api/api.js'
import { buildAssistantMessage } from 'src/components/AIassistant/assistantResponseAdapter.js'
import { sendAiChatMessage } from 'src/api/api.js'

/**
 * Composable for SSE streaming AI chat.
 * Provides sendMessage with auto-degradation to sync endpoint.
 *
 * @returns {{
 *   sendMessage: (messages: Array<{role: string, content: string}>, opts: {sessionId?: string, onMessage?: (event: object) => void}) => Promise<object>,
 *   isStreaming: import('vue').Ref<boolean>,
 *   progress: import('vue').Ref<{status: string, detail: string}>,
 *   streamedContent: import('vue').Ref<string>,
 * }}
 */
export function useAiChatStream() {
  const isStreaming = ref(false)
  const progress = ref({ status: '', detail: '' })
  const streamedContent = ref('')

  /**
   * Parse SSE text chunks from a ReadableStream reader.
   * Calls onEvent for each complete SSE data frame.
   */
  async function consumeSSEStream(reader, onEvent) {
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        const trimmed = line.trim()
        if (!trimmed.startsWith('data: ')) continue
        const payload = trimmed.slice(6)
        if (payload === '[DONE]') return

        try {
          const event = JSON.parse(payload)
          onEvent(event)
        } catch {
          // ignore parse errors for partial frames
        }
      }
    }
  }

  /**
   * Fallback to synchronous /ai/chat endpoint.
   */
  async function fallbackToSync(messages, sessionId) {
    progress.value = { status: 'Processing...', detail: '' }
    const response = await sendAiChatMessage(messages, { sessionId })
    return buildAssistantMessage(response)
  }

  /**
   * Send a message via SSE streaming, with auto-degradation to sync.
   *
   * @param {Array<{role: string, content: string}>} messages
   * @param {{sessionId?: string, onMessage?: (event: {type: string, content?: string}) => void}} opts
   * @returns {Promise<object>} The final assistant message (buildAssistantMessage output)
   */
  async function sendMessage(messages, { sessionId, onMessage } = {}) {
    isStreaming.value = true
    progress.value = { status: 'Sending...', detail: '' }
    streamedContent.value = ''

    try {
      // Try SSE stream endpoint
      const response = await fetch('/api/ai/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages, session_id: sessionId }),
      })

      if (!response.ok) {
        console.warn('[useAiChatStream] Stream endpoint returned', response.status, '- falling back to sync')
        return await fallbackToSync(messages, sessionId)
      }

      const reader = response.body.getReader()
      let finalMessage = null
      let errorContent = null

      await consumeSSEStream(reader, (event) => {
        switch (event.type) {
          case 'status':
            progress.value = { status: event.status || '', detail: event.detail || '' }
            break
          case 'tool':
            progress.value = { status: event.tool || 'tool', detail: event.summary || '' }
            break
          case 'judge':
            progress.value = { status: 'Evaluating evidence', detail: event.summary || '' }
            break
          case 'content':
            streamedContent.value += event.content || ''
            onMessage?.({ type: 'content', content: streamedContent.value })
            break
          case 'result':
            finalMessage = buildAssistantMessage(event.data)
            break
          case 'error':
            errorContent = event.content || 'An error occurred.'
            break
        }
      })

      if (finalMessage) return finalMessage

      // Stream ended without a result event - build from accumulated content
      if (streamedContent.value) {
        return {
          role: 'assistant',
          content: streamedContent.value,
          parts: [{ type: 'text', content: streamedContent.value }],
        }
      }

      // Error or empty
      return {
        role: 'assistant',
        content: errorContent || 'An error occurred.',
        error: true,
      }
    } catch (err) {
      console.warn('[useAiChatStream] Stream failed:', err.message, '- falling back to sync')
      return await fallbackToSync(messages, sessionId)
    } finally {
      isStreaming.value = false
    }
  }

  return { sendMessage, isStreaming, progress, streamedContent }
}
