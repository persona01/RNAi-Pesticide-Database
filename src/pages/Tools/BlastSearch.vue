<template>
  <q-page class="blast-page">
    <BlastSearch />
  </q-page>
</template>

<script setup lang="ts">
import BlastSearch from 'src/components/BlastSearch.vue';
</script>

<style scoped>
.blast-page {
  min-height: calc(100vh - 50px);
}
</style>
