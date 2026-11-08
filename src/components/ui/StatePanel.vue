<template>
  <div class="state-panel" :class="`state-panel--${variant}`" :role="variant === 'error' ? 'alert' : 'status'">
    <q-spinner-dots v-if="variant === 'loading'" size="28px" color="primary" />
    <q-icon v-else :name="resolvedIcon" size="30px" class="state-icon" />

    <p v-if="title" class="state-title">{{ title }}</p>
    <p class="state-text">
      <slot>{{ message }}</slot>
    </p>

    <div v-if="$slots.action" class="state-actions">
      <slot name="action" />
    </div>
  </div>
</template>

<script setup>
const props = defineProps({
  variant: {
    type: String,
    default: 'empty',
    validator: (value) => ['empty', 'loading', 'error'].includes(value),
  },
  title: { type: String, default: '' },
  message: { type: String, default: '' },
  icon: { type: String, default: '' },
})

const defaultIcons = {
  empty: 'inbox',
  error: 'error_outline',
}

const resolvedIcon = props.icon || defaultIcons[props.variant] || 'inbox'
</script>

<style scoped>
.state-panel {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 48px 24px;
  border: 1px dashed var(--ui-border-strong);
  border-radius: var(--ui-radius);
  background: var(--ui-surface);
  text-align: center;
}

.state-panel--error {
  border-style: solid;
  border-color: #f0c9c9;
  background: #fffafa;
}

.state-icon {
  color: var(--ui-primary);
}

.state-panel--error .state-icon {
  color: #b3261e;
}

.state-title {
  margin: 6px 0 0;
  color: var(--ui-text);
  font-size: 1rem;
  font-weight: 600;
}

.state-text {
  margin: 0;
  max-width: 520px;
  color: var(--ui-text-muted);
  font-size: 0.93rem;
  line-height: 1.65;
}

.state-actions {
  margin-top: 8px;
}
</style>
