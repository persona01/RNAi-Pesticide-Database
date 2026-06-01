<template>
  <form class="assistant-composer" @submit.prevent="$emit('send')">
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
})

defineEmits(['update:modelValue', 'send'])
</script>

<style scoped>
.assistant-composer {
  border: 1px solid #dfe5df;
  border-radius: 24px;
  background: #ffffff;
  box-shadow: 0 18px 50px rgba(17, 24, 39, 0.08);
  padding: 10px 12px 12px;
}

.composer-input {
  max-height: 190px;
  min-height: 58px;
  padding: 2px 6px;
  color: #111827;
  font-size: 0.98rem;
  line-height: 1.6;
}

.composer-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 4px 2px 0 8px;
}

.composer-tip {
  color: #7a827c;
  font-size: 0.78rem;
}
</style>
