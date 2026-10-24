<template>
  <section class="workbench-assistant" aria-label="AI response" aria-live="polite">
    <div ref="answerPane" class="answer-pane">
      <article v-for="(entry, index) in entries" :key="index" class="answer-entry">
        <p class="question">{{ entry.question }}</p>
        <MarkdownAnswer :content="entry.answer" />
      </article>
      <article v-if="busy" class="answer-entry" aria-busy="true">
        <p class="question">{{ pendingQuestion }}</p>
        <MarkdownAnswer v-if="chat.streamedContent.value" :content="chat.streamedContent.value" />
        <p v-else role="status">Generating answer…</p>
      </article>
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-if="storageError" role="status">{{ storageError }}</p>
      <p v-if="!entries.length && !busy && !error" class="empty-answer">Ask a question below. Completed answers are saved in this browser and restored after refresh.</p>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import MarkdownAnswer from 'src/components/AIassistant/MarkdownAnswer.vue'
import { useAiChatStream } from 'src/composables/useAiChatStream.js'
import { useWorkbenchConversation } from 'src/composables/useWorkbenchConversation.js'

const props = defineProps({
  workbenchContext: { type: Object, required: true },
  materials: { type: Array, required: true },
  saveWorkspace: { type: Function, required: true },
  workspaceDirty: Boolean,
})
const emit = defineEmits(['busy-change'])
const chat = useAiChatStream()
const { entries, key, append, storageError } = useWorkbenchConversation(() => props.workbenchContext)
const pendingQuestion = ref('')
const error = ref('')
const preparing = ref(false)
const answerPane = ref(null)
const busy = computed(() => chat.isStreaming.value || preparing.value)
watch(busy, value => emit('busy-change', value), { immediate: true })
watch(key, () => {
  chat.cancel()
  pendingQuestion.value = ''
  error.value = ''
})
watch([entries, () => chat.streamedContent.value, busy], async () => {
  await nextTick()
  if (answerPane.value) answerPane.value.scrollTop = answerPane.value.scrollHeight
})

async function askQuestion(value, { sequence, paper } = {}) {
  const question = String(value || '').trim()
  if (!question || busy.value) return { error: true, content: 'Enter a question first.' }
  preparing.value = true
  pendingQuestion.value = question
  error.value = ''
  const requestKey = key.value
  let sequenceContext
  try {
    if ((sequence || paper) && props.workspaceDirty) await props.saveWorkspace()
    if (sequence) {
      const material = props.materials.find(item => item.id === sequence.material_id && item.kind === 'sequence')
      if (!material?.content_hash) throw new Error('Save the sequence material first.')
      sequenceContext = {
        workspace_id: props.workbenchContext.workspace_id,
        records: [{ ...sequence, content_hash: material.content_hash }],
      }
    }
  } catch (cause) {
    preparing.value = false
    error.value = cause?.message || 'Could not save the material. Please try again.'
    return { error: true, content: cause?.message || 'Could not save the material. Please try again.' }
  }
  if (requestKey !== key.value) { preparing.value = false; return { error: true, content: 'The question context changed.' } }
  preparing.value = false
  const reportFollowup = !paper && props.workbenchContext.report_id ? {
    workspace_id: props.workbenchContext.workspace_id,
    report_id: props.workbenchContext.report_id,
    evidence_unit_ids: props.workbenchContext.evidence_unit_ids || [],
  } : undefined
  const paperFollowup = paper ? {
    workspace_id: props.workbenchContext.workspace_id,
    material_id: paper.material_id,
  } : undefined
  const result = await chat.sendMessage([{ role: 'user', content: question }], {
    reportFollowup, paperFollowup, sequenceContext,
  })
  if (requestKey !== key.value) return result
  if (!result?.error) append(question, result?.markdown || result?.content || '', requestKey)
  else error.value = result.content || 'The question could not be answered. Please try again.'
  return result
}

defineExpose({ askQuestion, cancel: chat.cancel })
</script>

<style scoped>
.workbench-assistant { width: 100%; height: 100%; min-height: 0; overflow: hidden; }
.answer-pane { width: 100%; height: 100%; overflow: auto; overflow-wrap: anywhere; }
.answer-entry { padding-bottom: 16px; margin-bottom: 16px; border-bottom: 1px solid #e1e9ef; }
.question { font-weight: 600; white-space: pre-wrap; }
.empty-answer {
  margin: 4px 0;
  padding: 6px 4px;
  color: #71817c;
  font-family: inherit;
  font-size: 13px;
  font-weight: 400;
  line-height: 1.75;
  letter-spacing: 0.01em;
}
</style>
