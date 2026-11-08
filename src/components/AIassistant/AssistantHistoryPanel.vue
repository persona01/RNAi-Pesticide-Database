<template>
  <aside class="assistant-history">
    <div class="history-header">
      <div>
        <div class="history-eyebrow">AI Assistant</div>
        <h2 class="history-title">History</h2>
      </div>
      <q-btn flat round dense icon="add" class="history-new-btn" @click="$emit('create')">
        <q-tooltip>New chat</q-tooltip>
      </q-btn>
    </div>

    <div class="history-list">
      <button
        v-for="session in sessions"
        :key="session.id"
        type="button"
        class="history-item"
        :class="{ active: session.id === activeSessionId }"
        @click="$emit('select', session.id)"
      >
        <span class="history-dot"></span>
        <span class="history-copy">
          <span class="history-summary">{{ session.summary }}</span>
          <span class="history-meta">{{ messageCountLabel(session) }}</span>
        </span>
        <q-btn
          flat
          round
          dense
          size="sm"
          icon="delete_outline"
          class="history-delete"
          @click.stop="$emit('delete', session.id)"
        >
          <q-tooltip>Delete chat</q-tooltip>
        </q-btn>
      </button>
    </div>
  </aside>
</template>

<script setup>
defineProps({
  sessions: {
    type: Array,
    required: true,
  },
  activeSessionId: {
    type: String,
    default: null,
  },
})

defineEmits(['create', 'select', 'delete'])

const messageCountLabel = (session) => {
  const count = Array.isArray(session.messages) ? session.messages.length : 0
  if (count === 0) return 'No messages'
  if (count === 1) return '1 message'
  return `${count} messages`
}
</script>

<style scoped>
.assistant-history {
  display: flex;
  min-height: 100%;
  flex-direction: column;
  padding: 14px;
  border-right: 1px solid #e6e9e5;
  background: #f1f3f2;
}

.history-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 6px 16px;
}

.history-eyebrow {
  color: var(--ui-text-soft);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.history-title {
  margin: 2px 0 0;
  color: var(--ui-text);
  font-size: 1.08rem;
  font-weight: 700;
}

.history-new-btn {
  color: var(--ui-primary-dark);
  background: var(--ui-bg);
  box-shadow: 0 1px 2px rgba(17, 24, 39, 0.06);
}

.history-list {
  display: grid;
  gap: 4px;
  overflow-y: auto;
  padding-right: 2px;
}

.history-item {
  display: grid;
  grid-template-columns: 8px minmax(0, 1fr) 28px;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 52px;
  padding: 9px 8px;
  border: 1px solid transparent;
  border-radius: 14px;
  background: transparent;
  color: var(--ui-text);
  text-align: left;
  cursor: pointer;
  transition: background 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}

.history-item:hover {
  background: #e9edeb;
}

.history-item.active {
  border-color: #dce5dc;
  background: var(--ui-bg);
  box-shadow: 0 8px 22px rgba(17, 24, 39, 0.06);
}

.history-dot {
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: #c2cac3;
}

.history-item.active .history-dot {
  background: var(--ui-primary-dark);
}

.history-copy {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.history-summary {
  overflow: hidden;
  color: var(--ui-text);
  font-size: 0.9rem;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.history-meta {
  color: #7a827c;
  font-size: 0.74rem;
}

.history-delete {
  color: #8a948d;
  opacity: 0;
  transition: opacity 0.16s ease, color 0.16s ease;
}

.history-item:hover .history-delete,
.history-item.active .history-delete {
  opacity: 1;
}

.history-delete:hover {
  color: #b3261e;
}

@media (max-width: 780px) {
  .assistant-history {
    max-height: 220px;
    min-height: 0;
    border-right: 0;
    border-bottom: 1px solid #e6e9e5;
  }
}
</style>
