<template>
  <BaseSearchPage
    page-title="HIGS Data"
    table-name="higs"
    detail-route-name="higs-detail"
    export-file-name="higs-data.csv"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseSearchPage from '../../components/Search/BaseSearchPage.vue'

export default defineComponent({
  name: 'HIGS',
  components: {
    BaseSearchPage,
  },
})
</script>
