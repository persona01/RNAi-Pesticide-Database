<template>
  <BaseSearchPage
    page-title="VIGS Data"
    table-name="vigs"
    detail-route-name="vigs-detail"
    export-file-name="vigs-data.csv"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseSearchPage from '../../components/Search/BaseSearchPage.vue'

export default defineComponent({
  name: 'VIGS',
  components: {
    BaseSearchPage,
  },
})
</script>
