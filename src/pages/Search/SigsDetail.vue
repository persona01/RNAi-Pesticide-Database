<template>
  <BaseDetailPage
    title="SIGS Entry Details"
    table-name="sigs"
    back-route="/sigs"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseDetailPage from '../../components/DetailPage/BaseDetailPage.vue'

export default defineComponent({
  name: 'SigsDetail',
  components: {
    BaseDetailPage,
  },
})
</script>
