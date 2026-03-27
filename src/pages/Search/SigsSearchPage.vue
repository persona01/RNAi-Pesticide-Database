<template>
  <BaseSearchPage
    page-title="Data"
    table-name="sigs"
    :columns="allColumns"
    :default-selected-columns="selectedColumns"
    detail-route-name="sigs-detail"
    export-file-name="sigs-data.csv"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseSearchPage from '../../components/Search/BaseSearchPage.vue'
import { allColumns, selectedColumns } from './Sigscolumns.js'

export default defineComponent({
  name: 'SIGS',
  components: {
    BaseSearchPage,
  },
  setup() {
    return {
      allColumns,
      selectedColumns,
    }
  },
})
</script>
