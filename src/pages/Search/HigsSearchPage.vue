<template>
  <BaseSearchPage
    page-title="Data"
    table-name="higs"
    :columns="allColumns"
    :default-selected-columns="selectedColumns"
    detail-route-name="higs-detail"
    export-file-name="higs-data.csv"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseSearchPage from '../../components/Search/BaseSearchPage.vue'
import { allColumns, selectedColumns } from './Higscolumns.js'

export default defineComponent({ // Force Update
  name: 'HIGS',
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