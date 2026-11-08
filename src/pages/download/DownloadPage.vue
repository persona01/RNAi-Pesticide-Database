<template>
  <q-page class="download-page">
    <div class="ui-page">
      <header class="ui-page-header">
        <div class="ui-eyebrow">Data</div>
        <h1 class="ui-title">Download datasets</h1>
        <p class="ui-lead">
          Export any of the five RNAi delivery sections. Each row offers the same data in
          CSV, XLSX and ZIP form.
        </p>
      </header>

      <q-banner v-if="!downloadsEnabled" rounded class="bg-grey-2 text-grey-9">
        Downloads are disabled in production.
      </q-banner>

      <div v-else class="ui-card table-card">
        <table class="ui-table">
          <thead>
            <tr>
              <th scope="col">Data set</th>
              <th scope="col" class="is-action">CSV</th>
              <th scope="col" class="is-action">XLSX</th>
              <th scope="col" class="is-action">ZIP</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in datasets" :key="item.name">
              <td class="dataset-name">{{ item.name }}</td>
              <td class="is-action">
                <q-btn unelevated dense color="primary" class="format-btn" label="CSV" @click="downloadFile(item.name, 'csv')" />
              </td>
              <td class="is-action">
                <q-btn unelevated dense color="primary" class="format-btn" label="XLSX" @click="downloadFile(item.name, 'xlsx')" />
              </td>
              <td class="is-action">
                <q-btn unelevated dense color="primary" class="format-btn" label="ZIP" @click="downloadFile(item.name, 'zip')" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </q-page>
</template>

<script setup>
import { ref } from 'vue'
import { useQuasar } from 'quasar'
import { downloadTableData, downloadsEnabled } from 'src/api/api.js'

const $q = useQuasar()

const datasets = ref([
  { name: 'SIGS' },
  { name: 'HIGS' },
  { name: 'MIGS' },
  { name: 'VIGS' },
  { name: 'Others' }
])

const downloadFile = (datasetName, format) => {
  // Map display name to backend table name
  const tableMap = {
    'SIGS': 'sigs',
    'HIGS': 'higs',
    'MIGS': 'migs',
    'VIGS': 'vigs',
    'Others': 'others'
  }

  const tableName = tableMap[datasetName]
  if (!tableName) return

  try {
    downloadTableData(tableName, format)
  } catch (err) {
    const errorText = err?.response?.data?.error || err?.message || 'Download failed'
    $q.notify({
      type: 'negative',
      message: errorText,
    })
    console.error('Download failed:', err)
  }
}
</script>

<style scoped>
.download-page {
  min-height: calc(100vh - 50px);
}

.table-card {
  overflow: hidden;
}

.dataset-name {
  font-weight: 600;
}

.format-btn {
  min-width: 76px;
  border-radius: var(--ui-radius-sm);
  font-size: 0.82rem;
  font-weight: 600;
}
</style>
