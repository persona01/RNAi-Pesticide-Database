<template>
  <img
    ref="imageRef"
    :src="activeSrc"
    :alt="alt"
    :width="width"
    :height="height"
    :style="imageStyle"
    loading="lazy"
    decoding="async"
  />
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps({
  src: {
    type: String,
    required: true,
  },
  alt: {
    type: String,
    default: '',
  },
  width: {
    type: [Number, String],
    default: undefined,
  },
  height: {
    type: [Number, String],
    default: undefined,
  },
  aspectRatio: {
    type: String,
    default: '',
  },
  rootMargin: {
    type: String,
    default: '300px 0px',
  },
})

const imageRef = ref(null)
const activeSrc = ref(undefined)
let observer = null

const imageStyle = computed(() => (
  props.aspectRatio
    ? { aspectRatio: props.aspectRatio }
    : undefined
))

const load = () => {
  activeSrc.value = props.src
}

onMounted(() => {
  if (typeof IntersectionObserver === 'undefined' || !imageRef.value) {
    load()
    return
  }

  observer = new IntersectionObserver((entries) => {
    if (entries.some((entry) => entry.isIntersecting)) {
      load()
      observer?.disconnect()
      observer = null
    }
  }, {
    rootMargin: props.rootMargin,
  })

  observer.observe(imageRef.value)
})

onBeforeUnmount(() => {
  observer?.disconnect()
})
</script>
