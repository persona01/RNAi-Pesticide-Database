<template>
  <BaseDetailPage
    title="Others Entry Details"
    table-name="others"
    back-route="/others"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseDetailPage from '../../components/DetailPage/BaseDetailPage.vue'

export default defineComponent({
  name: 'OthersDetail',
  components: {
    BaseDetailPage,
  },
})
</script>
