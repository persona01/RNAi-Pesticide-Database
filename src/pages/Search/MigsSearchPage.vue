<template>
  <BaseSearchPage
    page-title="Data Search"
    table-name="migs"
    :columns="allColumns"
    :default-selected-columns="selectedColumns"
    detail-route-name="migs-detail"
    export-file-name="migs-data.csv"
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