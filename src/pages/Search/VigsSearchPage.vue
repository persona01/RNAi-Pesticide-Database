<template>
  <BaseSearchPage
    page-title="Data"
    data-source-path="data/VIGS.csv"
    :columns="allColumns"
    :default-selected-columns="selectedColumns"
    detail-route-name="vigs-detail"
    export-file-name="vigs-data.csv"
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
// 注意：VIGS 的列定义文件名为 Vigscolumn.tsx (单数 column)
import { allColumns, selectedColumns } from './Vigscolumn' 

export default defineComponent({
  name: 'VIGS',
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