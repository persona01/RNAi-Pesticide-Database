<template>
  <BaseSearchPage
    page-title="MIGS Data"
    table-name="migs"
    detail-route-name="migs-detail"
    export-file-name="migs-data.csv"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseSearchPage from '../../components/Search/BaseSearchPage.vue'

export default defineComponent({
  name: 'MIGS',
  components: {
    BaseSearchPage,
  },
})
</script>
