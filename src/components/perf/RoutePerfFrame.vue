<template>
  <slot />
</template>

<script setup>
import { onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { markPageFrameRendered } from 'src/utils/perfTracker.js'

const props = defineProps({
  scope: {
    type: String,
    default: 'page',
  },
})

const route = useRoute()

onMounted(() => {
  void markPageFrameRendered(route, props.scope)
})
</script>
