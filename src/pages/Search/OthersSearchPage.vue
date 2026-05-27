<template>
  <BaseSearchPage
    page-title="OTHERS Data"
    table-name="others"
    detail-route-name="others-detail"
    export-file-name="others-data.csv"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseSearchPage from '../../components/Search/BaseSearchPage.vue'

export default defineComponent({
  name: 'Others',
  components: {
    BaseSearchPage,
  },
})
</script>
