<template>
  <BaseSearchPage
    page-title="SIGS Data"
    table-name="sigs"
    detail-route-name="sigs-detail"
    export-file-name="sigs-data.csv"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseSearchPage from '../../components/Search/BaseSearchPage.vue'

export default defineComponent({
  name: 'SIGS',
  components: {
    BaseSearchPage,
  },
})
</script>
