<template>
  <div class="markdown-answer" v-html="renderedHtml"></div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { renderMarkdown } from 'src/components/AIassistant/markdownRenderer.js'

const props = defineProps<{
  content: string
}>()

const renderedHtml = computed(() => renderMarkdown(props.content || ''))
</script>

<style scoped>
.markdown-answer {
  display: grid;
  gap: 14px;
  width: 100%;
  max-width: 100%;
  min-width: 0;
  color: #111827;
  line-height: 1.8;
  font-size: 0.98rem;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.markdown-answer :deep(h2),
.markdown-answer :deep(h3) {
  margin: 0;
  font-weight: 800;
  color: #0f172a;
}

.markdown-answer :deep(h1),
.markdown-answer :deep(h4),
.markdown-answer :deep(h5),
.markdown-answer :deep(h6) {
  margin: 0;
  font-weight: 800;
  color: #0f172a;
}

.markdown-answer :deep(h2) {
  font-size: 1.18rem;
}

.markdown-answer :deep(h3) {
  font-size: 1.05rem;
}

.markdown-answer :deep(h1) {
  font-size: 1.34rem;
}

.markdown-answer :deep(h4) {
  font-size: 0.98rem;
}

.markdown-answer :deep(h5) {
  font-size: 0.95rem;
}

.markdown-answer :deep(h6) {
  font-size: 0.92rem;
}

.markdown-answer :deep(.markdown-paragraph) {
  margin: 0;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.markdown-answer :deep(.markdown-list) {
  margin: 0;
  padding-left: 1.2rem;
  display: grid;
  gap: 6px;
}

.markdown-answer :deep(.markdown-list li) {
  overflow-wrap: anywhere;
  word-break: break-word;
}

.markdown-answer :deep(.markdown-table-wrap) {
  overflow: hidden;
  border: 1px solid #d7dce2;
  border-radius: 10px;
  background: #fff;
}

.markdown-answer :deep(.markdown-table) {
  width: 100%;
  border-collapse: collapse;
  min-width: 0;
  table-layout: fixed;
}

.markdown-answer :deep(.markdown-table th),
.markdown-answer :deep(.markdown-table td) {
  border: 1px solid #d7dce2;
  padding: 10px 12px;
  text-align: left;
  vertical-align: top;
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.markdown-answer :deep(.markdown-table th) {
  background: #f8fafc;
  font-weight: 700;
}

.markdown-answer :deep(.markdown-blockquote) {
  margin: 0;
  padding: 0.2rem 0 0.2rem 1rem;
  border-left: 3px solid #cbd5e1;
  color: #334155;
}

.markdown-answer :deep(.markdown-blockquote p) {
  margin: 0;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.markdown-answer :deep(.markdown-rule) {
  width: 100%;
  height: 1px;
  margin: 0;
  border: 0;
  background: #dbe2e8;
}

.markdown-answer :deep(strong) {
  font-weight: 800;
}

.markdown-answer :deep(code) {
  padding: 0.1rem 0.3rem;
  border-radius: 4px;
  background: #f1f5f9;
  font-size: 0.92em;
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.markdown-answer :deep(a) {
  color: #166534;
  text-decoration: underline;
  text-underline-offset: 3px;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.markdown-answer :deep(.markdown-code-block) {
  overflow: hidden;
  border-radius: 12px;
  border: 1px solid #d7dce2;
  background: #0f172a;
  color: #e5eefb;
}

.markdown-answer :deep(.markdown-code-language) {
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid rgba(226, 232, 240, 0.18);
  font-size: 0.8rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #cbd5e1;
}

.markdown-answer :deep(.markdown-code-block pre) {
  margin: 0;
  padding: 0.9rem 1rem;
  overflow-x: hidden;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.markdown-answer :deep(.markdown-code-block code) {
  padding: 0;
  background: transparent;
  color: inherit;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
}
</style>
