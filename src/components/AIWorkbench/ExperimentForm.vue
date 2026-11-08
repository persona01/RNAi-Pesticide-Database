<template>
  <section class="experiment-form" aria-label="Your experiment">
    <p class="text-caption text-grey-7">
      Enter what you already have. Every field is optional, but at least one must be filled. These
      values stay as entered; nothing here is checked against the database or a model.
    </p>
    <div class="row q-col-gutter-sm">
      <q-input
        v-model="form.target_gene"
        class="col"
        dense
        outlined
        label="Target gene"
        maxlength="200"
        :disable="disabled || saving"
      />
      <q-input
        v-model="form.target_pest"
        class="col"
        dense
        outlined
        label="Target pest"
        maxlength="200"
        :disable="disabled || saving"
      />
    </div>
    <q-select
      v-model="form.rna_type"
      dense
      outlined
      clearable
      emit-value
      map-options
      label="RNA type"
      :options="rnaTypes"
      :disable="disabled || saving"
    />
    <q-input
      v-model="form.delivery"
      dense
      outlined
      label="Delivery method"
      maxlength="300"
      :disable="disabled || saving"
    />
    <div class="efficacy">
      <span class="efficacy-title">Efficacy</span>
      <q-select
        v-model="form.efficacy.endpoint"
        dense
        outlined
        clearable
        emit-value
        map-options
        label="Endpoint"
        :options="endpoints"
        :disable="disabled || saving"
      />
      <div class="row q-col-gutter-sm">
        <q-input
          v-model="form.efficacy.value"
          class="col"
          dense
          outlined
          type="number"
          label="Value"
          min="0"
          step="any"
          :disable="disabled || saving"
        />
        <q-input
          v-model="form.efficacy.unit"
          class="col"
          dense
          outlined
          label="Unit"
          maxlength="20"
          placeholder="%"
          :disable="disabled || saving"
        />
      </div>
    </div>
    <q-input
      v-model="form.sequence"
      dense
      outlined
      type="textarea"
      autogrow
      :rows="3"
      label="RNA sequence"
      :maxlength="sequenceLimit"
      :disable="disabled || saving"
    />
    <p v-if="error" role="alert" class="text-negative text-caption q-mb-none">{{ error }}</p>
    <div class="row justify-end q-gutter-sm">
      <q-btn flat label="Cancel" :disable="saving" @click="emit('cancel')" />
      <q-btn
        unelevated
        color="primary"
        label="Save and analyze"
        :loading="saving"
        :disable="disabled"
        @click="submit"
      />
    </div>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import {
  EXPERIMENT_ENDPOINTS,
  EXPERIMENT_SEQUENCE_LIMIT,
  createExperimentSource,
} from './materialImport.js'

defineProps({
  disabled: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
})
const emit = defineEmits(['submit', 'cancel'])
const endpoints = EXPERIMENT_ENDPOINTS
const rnaTypes = [
  { label: 'siRNA', value: 'siRNA' },
  { label: 'dsRNA', value: 'dsRNA' },
  { label: 'Unclassified', value: 'unclassified' },
]
const sequenceLimit = EXPERIMENT_SEQUENCE_LIMIT
const form = ref({
  target_gene: '',
  target_pest: '',
  rna_type: '',
  delivery: '',
  sequence: '',
  efficacy: { endpoint: '', value: '', unit: '%' },
})
const error = ref('')

function submit() {
  error.value = ''
  try {
    emit('submit', createExperimentSource(form.value))
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  }
}

defineExpose({ submit, error, form })
</script>

<style scoped>
.experiment-form {
  display: grid;
  gap: 10px;
}
.experiment-form .text-caption {
  margin: 0;
}
.efficacy {
  display: grid;
  gap: 8px;
}
.efficacy-title {
  font-size: 12px;
  font-weight: 600;
  color: #4f655d;
}
</style>
