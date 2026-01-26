<template>
  <BaseSearchPage
    page-title="Data Search"
    data-source-path="data/MIGS.csv"
    :columns="allColumns"
    :default-selected-columns="selectedColumns"
    detail-route-name="migs-detail"
    export-file-name="migs-data.csv"
    :csv-process-keys="[
      'Codon for readthrough',
      'Noncanonical charged amino acids',
      'Readthrough mechanism',
    ]"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseSearchPage from '../../components/Search/BaseSearchPage.vue'
import { allColumns, selectedColumns } from './Migscolumn.js'

export default defineComponent({
  name: 'MIGS',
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