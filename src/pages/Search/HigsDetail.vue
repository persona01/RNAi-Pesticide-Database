<template>
  <BaseDetailPage
    title="HIGS Entry Details"
    table-name="higs"
    back-route="/higs"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseDetailPage from '../../components/DetailPage/BaseDetailPage.vue'

export default defineComponent({
  name: 'HigsDetail',
  components: {
    BaseDetailPage,
  },
})
</script>
