<template>
  <form class="assistant-composer" :class="`composer-${variant}`" @submit.prevent="$emit('send')">
    <q-input
      :model-value="modelValue"
      type="textarea"
      autogrow
      borderless
      class="composer-input"
      placeholder="Ask about the RNA pesticide database..."
      :disable="loading"
      @update:model-value="$emit('update:modelValue', $event)"
      @keydown.enter.exact.prevent="$emit('send')"
    />

    <div class="composer-footer">
      <span class="composer-tip">Enter to send · Shift+Enter for newline</span>
      <q-btn
        unelevated
        round
        color="primary"
        icon="arrow_upward"
        type="submit"
        :loading="loading"
        :disable="!modelValue.trim()"
      >
        <q-tooltip>Send</q-tooltip>
      </q-btn>
    </div>
  </form>
</template>

<script setup>
defineProps({
  modelValue: {
    type: String,
    required: true,
  },
  loading: {
    type: Boolean,
    default: false,
  },
  variant: {
    type: String,
    default: 'compact',
    validator: (value) => ['hero', 'compact'].includes(value),
  },
})

defineEmits(['update:modelValue', 'send'])
</script>

<style scoped>
.assistant-composer {
  overflow: hidden;
  border: 1px solid #d9e1e3;
  border-radius: 22px;
  background: var(--ui-bg);
  box-shadow: 0 18px 46px rgba(17, 24, 39, 0.08);
}

.composer-hero {
  border: 2px solid var(--ui-primary);
  border-radius: 16px;
  box-shadow: 0 18px 36px rgba(36, 95, 99, 0.14);
}

.composer-input {
  max-height: 190px;
  min-height: 58px;
  padding: 2px 14px;
  color: var(--ui-text);
  font-size: 0.98rem;
  line-height: 1.6;
}

.composer-hero .composer-input {
  min-height: 160px;
  max-height: 210px;
  padding: 14px 22px 4px;
  font-size: 1.04rem;
}

.composer-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 4px 14px 12px 18px;
  border-top: 1px solid #edf1f2;
  background: #fbfcfc;
}

.composer-hero .composer-footer {
  padding: 10px 14px 12px;
}

.composer-tip {
  color: var(--ui-text-soft);
  font-size: 0.78rem;
}

@media (max-width: 780px) {
  .composer-hero .composer-input {
    min-height: 144px;
    padding: 12px 16px 4px;
  }

  .composer-tip {
    max-width: 190px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}
</style>
