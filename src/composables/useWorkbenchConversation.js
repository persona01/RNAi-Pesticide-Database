import { computed, ref, watch } from 'vue'
import { getAIArticleSearchSessionId } from '../utils/aiArticleSearchSession.js'

export function useWorkbenchConversation(context) {
  const entries = ref([])
  const storageError = ref('')
  const key = computed(() => {
    const value = context()
    if (!value.workspace_id) return ''
    return `ai-workbench:conversation:en:${getAIArticleSearchSessionId()}:${value.workspace_id}:${value.report_id || 'materials'}`
  })
  watch(key, (value) => {
    entries.value = []
    storageError.value = ''
    if (!value) return
    try {
      const saved = JSON.parse(window.localStorage.getItem(value) || '[]')
      if (Array.isArray(saved)) entries.value = saved.filter(item =>
        item && typeof item.question === 'string' && typeof item.answer === 'string' && item.answer.trim(),
      ).slice(-20)
    } catch { storageError.value = 'Saved answers could not be loaded in this browser.' }
  }, { immediate: true, flush: 'sync' })

  function append(question, answer, expectedKey) {
    if (!expectedKey || expectedKey !== key.value || !answer.trim()) return
    entries.value = [...entries.value, { question, answer, created_at: new Date().toISOString() }].slice(-20)
    try {
      window.localStorage.setItem(key.value, JSON.stringify(entries.value))
      storageError.value = ''
    } catch { storageError.value = 'This answer is visible, but could not be saved in this browser.' }
  }
  return { entries, key, append, storageError }
}
