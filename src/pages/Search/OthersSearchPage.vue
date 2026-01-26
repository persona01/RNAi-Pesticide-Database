<template>
  <BaseSearchPage
    page-title="Data"
    data-source-path="data/OTHERS.csv"
    :columns="allColumns"
    :default-selected-columns="selectedColumns"
    detail-route-name="others-detail"
    export-file-name="others-data.csv"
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
import { allColumns, selectedColumns } from './Otherscolumns.js'

export default defineComponent({
  name: 'Others',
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