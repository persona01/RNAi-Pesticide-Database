<template>
  <BaseDetailPage
    title="VIGS Entry Details"
    table-name="vigs"
    back-route="/vigs"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseDetailPage from '../../components/DetailPage/BaseDetailPage.vue'

export default defineComponent({
  name: 'VigsDetail',
  components: {
    BaseDetailPage,
  },
})
</script>
