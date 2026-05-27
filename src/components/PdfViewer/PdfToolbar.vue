<template>
  <div class="pdf-toolbar row items-center justify-center q-pa-sm bg-grey-2 border-bottom relative-position">
    <div class="row items-center q-gutter-sm">
      <q-btn
        flat
        round
        dense
        icon="chevron_left"
        color="primary"
        :disable="!canPrev || loading"
        @click="$emit('prev-page')"
      >
        <q-tooltip>Previous Page</q-tooltip>
      </q-btn>
      
      <div class="row items-center no-wrap text-caption text-weight-medium text-grey-8">
        <q-input
          v-model.number="inputPage"
          dense
          outlined
          bg-color="white"
          class="page-input q-mr-sm text-center"
          :disable="loading || totalPages === 0"
          @keyup.enter="handleJump"
          @blur="handleJump"
          hide-bottom-space
          :rules="[val => (val >= 1 && val <= totalPages) || 'Invalid']"
        />
        <span> / {{ totalPages || '-' }}</span>
      </div>

      <q-btn
        flat
        round
        dense
        icon="chevron_right"
        color="primary"
        :disable="!canNext || loading"
        @click="$emit('next-page')"
      >
        <q-tooltip>Next Page</q-tooltip>
      </q-btn>
    </div>

    <!-- Loading indicator absolutely positioned to the right to keep center section centered -->
    <div class="absolute-right q-mr-md flex items-center" style="height: 100%">
       <span v-if="loading" class="text-caption text-grey-6">
         <q-spinner size="1em" color="primary" class="q-mr-xs"/>
         Loading...
       </span>
    </div>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'

const props = defineProps({
  currentPage: {
    type: Number,
    required: true
  },
  totalPages: {
    type: Number,
    required: true
  },
  canPrev: {
    type: Boolean,
    default: false
  },
  canNext: {
    type: Boolean,
    default: false
  },
  loading: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['prev-page', 'next-page', 'jump-page'])

const inputPage = ref(props.currentPage)

// Keep local input syncd with actual current page
watch(() => props.currentPage, (newVal) => {
  inputPage.value = newVal
})

const handleJump = () => {
  if (inputPage.value !== props.currentPage && inputPage.value >= 1 && inputPage.value <= props.totalPages) {
    emit('jump-page', inputPage.value)
  } else {
    // Revert if invalid
    inputPage.value = props.currentPage
  }
}
</script>

<style scoped>
.pdf-toolbar {
  border-bottom: 1px solid #e0e0e0;
  border-top-left-radius: 8px;
  border-top-right-radius: 8px;
}
.page-input {
  width: 60px;
}
.page-input :deep(.q-field__control) {
  height: 32px;
  min-height: 32px;
}
.page-input :deep(.q-field__native) {
  text-align: center;
}
</style>
