<template>
  <q-page class="q-pa-md download-page">
    <div class="row justify-center">
      <div class="col-12 col-md-10 col-lg-8 q-mt-md">
        <!-- Title bar -->
        <div class="custom-title-container q-mb-lg">
          <div class="custom-title-pill">
            RNA Pesticide Data
          </div>
          <div class="custom-title-line"></div>
        </div>

        <!-- Table Container -->
        <q-card flat bordered class="q-mt-lg">
          <q-markup-table flat bordered class="custom-table" separator="horizontal">
            <thead>
              <tr class="bg-grey-2">
                <th class="text-center text-bold text-black" style="font-size: 14px; padding: 16px 0;">Data Set</th>
                <th class="text-center text-bold text-black" style="font-size: 14px; padding: 16px 0;">CSV</th>
                <th class="text-center text-bold text-black" style="font-size: 14px; padding: 16px 0;">XLSX</th>
                <th class="text-center text-bold text-black" style="font-size: 14px; padding: 16px 0;">ZIP</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in datasets" :key="item.name">
                <td class="text-center text-bold text-grey-9" style="font-size: 14px; padding: 16px 0;">{{ item.name }}</td>
                <td class="text-center">
                  <q-btn unelevated color="green-10" dense class="download-btn q-px-sm" label="CSV" @click="downloadFile(item.name, 'csv')" />
                </td>
                <td class="text-center">
                  <q-btn unelevated color="green-10" dense class="download-btn q-px-sm" label="XLSX" @click="downloadFile(item.name, 'xlsx')" />
                </td>
                <td class="text-center">
                  <q-btn unelevated color="green-10" dense class="download-btn q-px-sm" label="ZIP" @click="downloadFile(item.name, 'zip')" />
                </td>
              </tr>
            </tbody>
          </q-markup-table>
        </q-card>
      </div>
    </div>
  </q-page>
</template>

<script setup>
import { ref } from 'vue'
import { useQuasar } from 'quasar'
import { downloadTableData } from 'src/api/api.js'
import { measureAsync } from 'src/utils/perfTracker.js'

const $q = useQuasar()

const datasets = ref([
  { name: 'SIGS' },
  { name: 'HIGS' },
  { name: 'MIGS' },
  { name: 'VIGS' },
  { name: 'Others' }
])

const downloadFile = async (datasetName, format) => {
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
    await measureAsync('download export', () => downloadTableData(tableName, format), {
      metric: 'dataRequest',
      route: '/download',
      scope: 'download-page',
      label: 'download export',
      detail: `${datasetName} ${format} export requested`,
    })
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
  background-color: #fafafa;
  min-height: calc(100vh - 50px);
}

/* Custom Pill Title Styles */
.custom-title-container {
  display: flex;
  align-items: center;
  margin: 10px 0 20px 0;
  width: 100%;
}

.custom-title-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: auto;
  min-width: 200px;
  padding: 8px 50px; /* Text width + 100px (50px each side) */  border-radius: 50px;
  border: 2px solid #e8f5e9; /* Light Green border */
  color: #4caf50;          /* Green text */
  background-color: #ffffff;
  font-weight: bold;
  font-size: 1.5rem;
  box-shadow: 0 4px 10px rgba(76, 175, 80, 0.1); /* Green shadow */
  z-index: 2;
  white-space: nowrap;
}

.custom-title-line {
  flex-grow: 1;
  height: 2px;
  background-color: #e8f5e9; /* Light Green line */
  z-index: 1;
  margin-left: -2px; 
}
.custom-table {
  border-radius: 4px;
}
.custom-table th, .custom-table td {
  border-bottom: 1px solid #f0f0f0;
}
.download-btn {
  border-radius: 4px;
  min-width: 60px;
  font-size: 12px;
  font-weight: 500;
  text-transform: none;
}
</style>
