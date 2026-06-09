<template>
  <router-view v-slot="{ Component, route }">
    <RoutePerfFrame :key="`shell:${route.fullPath}`" scope="shell">
      <component :is="Component" />
    </RoutePerfFrame>
  </router-view>
</template>

<script setup>
import RoutePerfFrame from 'src/components/perf/RoutePerfFrame.vue'
</script>
