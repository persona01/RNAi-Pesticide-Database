<template>
  <BaseDetailPage
    title="MIGS Entry Details"
    table-name="migs"
    back-route="/migs"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseDetailPage from '../../components/DetailPage/BaseDetailPage.vue'

export default defineComponent({
  name: 'MigsDetail',
  components: {
    BaseDetailPage,
  },
})
</script>
