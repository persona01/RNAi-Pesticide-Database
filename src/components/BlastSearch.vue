<template>
  <div class="blast-container">
    <h1 class="page-title">BLAST Search Tool</h1>

    <div class="search-card">
      
      <div class="query-section">
        
        <div class="input-group">
          <label class="input-label">Query Sequence:</label>
          <textarea
            v-model="querySequence"
            class="sequence-input"
            placeholder="ATGCGT"
            rows="6"
          ></textarea>
        </div>

        <div class="input-group">
          <label class="input-label">Compare Against:</label>
          <div class="target-buttons">
            <button
              v-for="option in sequenceTargets"
              :key="option.value"
              type="button"
              @click="sequenceTarget = option.value"
              :class="['target-btn', sequenceTarget === option.value ? 'target-selected' : '']"
            >
              {{ option.label }}
            </button>
          </div>
        </div>

        
        <div class="params-grid">
          
          <div class="param-item">
            <label class="param-label">
              Match Score: {{ matchScore }}
            </label>
            <input
              type="range"
              v-model.number="matchScore"
              min="1"
              max="5"
              step="0.5"
              class="param-slider"
            >
          </div>

          
          <div class="param-item">
            <label class="param-label">
              Mismatch Penalty: {{ mismatchPenalty }}
            </label>
            <input
              type="range"
              v-model.number="mismatchPenalty"
              min="-5"
              max="0"
              step="0.5"
              class="param-slider"
            >
          </div>

          
          <div class="param-item">
            <label class="param-label">
              Gap Open Penalty: {{ gapOpenPenalty }}
            </label>
            <input
              type="range"
              v-model.number="gapOpenPenalty"
              min="-10"
              max="-1"
              step="1"
              class="param-slider"
            >
          </div>

          
          <div class="param-item">
            <label class="param-label">
              Gap Extend Penalty: {{ gapExtendPenalty }}
            </label>
            <input
              type="range"
              v-model.number="gapExtendPenalty"
              min="-5"
              max="-0.5"
              step="0.5"
              class="param-slider"
            >
          </div>
        </div>

        
        <div class="results-control">
          <label class="results-label">Results Count:</label>
          <input
            type="number"
            v-model.number="resultsCount"
            min="1"
            max="100"
            class="results-input"
          >
          <button @click="resetParams" class="reset-btn">Reset</button>
        </div>
      </div>

      
      <div class="database-section">
        <h3 class="database-title">Databases:</h3>
        <div class="database-buttons">
          <button
            v-for="db in databases"
            :key="db.value"
            @click="toggleDatabase(db.value)"
            :class="['db-btn', selectedDatabases.includes(db.value) ? 'db-selected' : '']"
          >
            {{ db.label }}
          </button>
        </div>
      </div>
    </div>

    
    <button @click="runBlastSearch" class="search-btn">Run BLAST Search</button>

    
    <div v-if="blastResults.length > 0" class="results-section">
      <h2>BLAST Results</h2>
      <div class="results-table-container">
        <table class="results-table">
          <thead>
            <tr>
              <th>Database</th>
              <th>Sequence ID</th>
              <th>Matched Field</th>
              <th>Score</th>
              <th>Identity (%)</th>
              <th>E-value</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="(result, index) in blastResults" :key="index">
              <tr>
                <td>{{ result.database }}</td>
                <td>
                  <span class="id-link" @click="goToDetail(result)">{{ result.id }}</span>
                </td>
                <td>{{ formatSequenceField(result.sequence_field) }}</td>
                <td>{{ result.score }}</td>
                <td>{{ result.identity }}%</td>
                <td>{{ result.evalue }}</td>
                <td>
                  <button @click="toggleExpand(index)" class="detail-btn">
                    {{ expandedIndex === index ? 'Hide' : 'Alignment' }}
                  </button>
                </td>
              </tr>
              
              <tr v-if="expandedIndex === index" class="alignment-row">
                <td colspan="7">
                  <div class="alignment-details">
                    <div class="stats-row">
                      <span>Matches: {{ result.matches }}</span>
                      <span>Gaps: {{ result.gaps }}</span>
                      <span>Length: {{ result.alignment_length }}</span>
                    </div>
                    <div class="alignment-viz">
                      <pre>Query  {{ String(result.query_start).padEnd(4) }}  {{ result.query_align }}  {{ result.query_end }}</pre>
                      <pre>             {{ result.midline }}</pre>
                      <pre>Sbjct  {{ String(result.subject_start).padEnd(4) }}  {{ result.subject_align }}  {{ result.subject_end }}</pre>
                    </div>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>

    
    <div v-if="isLoading" class="loading">
      <p>Loading and processing data...</p>
    </div>

    
    <div v-if="error" class="error">
      <p>Error: {{ error }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive } from 'vue';
import { useRouter } from 'vue-router';
import { runBlastn } from '../api/api';
import { measureAsync } from 'src/utils/perfTracker.js'

interface BlastResult {
  database: string
  id: string | number
  sequence_field: string
  score: number
  identity: number
  evalue: number | string
  matches: number
  gaps: number
  alignment_length: number
  query_start: number
  query_align: string
  query_end: number
  midline: string
  subject_start: number
  subject_align: string
  subject_end: number
  row_id: string | number
}

const router = useRouter();

const querySequence = ref(''); // Query sequence
const matchScore = ref(2); // Match score
const mismatchPenalty = ref(-0.5); // Mismatch penalty
const gapOpenPenalty = ref(-2); // Gap open penalty
const gapExtendPenalty = ref(-1); // Gap extension penalty
const resultsCount = ref(5); // Number of results
const sequenceTarget = ref('rna_pesticide');
const sequenceTargets = [
  { label: 'RNA Pesticide Sequence', value: 'rna_pesticide' },
  { label: 'Target mRNA Sequence', value: 'target_mrna' },
  { label: 'Both', value: 'both' },
];
const databases = reactive([
  { label: 'All', value: 'all' },
  { label: 'SIGS', value: 'sigs' },
  { label: 'MIGS', value: 'migs' },
  { label: 'HIGS', value: 'higs' },
  { label: 'VIGS', value: 'vigs' },
  { label: 'Others', value: 'others' }
]); // Database list (the five data sources in this project)
const selectedDatabases = ref<string[]>(['all']); // Selected databases, defaults to All
const blastResults = ref<BlastResult[]>([]); // BLAST search results
const isLoading = ref(false); // Loading state
const error = ref(''); // Error message
const expandedIndex = ref<number | null>(null); // Expanded detail index

const toggleExpand = (index: number) => {
  if (expandedIndex.value === index) {
    expandedIndex.value = null;
  } else {
    expandedIndex.value = index;
  }
};

const formatSequenceField = (field: string) => {
  if (field === 'Target mRNA Sequence' || field === 'mRNA Sequence' || field === 'mRNA  Sequence') {
    return 'Target mRNA Sequence';
  }
  return 'RNA Pesticide Sequence';
};

const goToDetail = (result: BlastResult) => {
  const table = result.database.toLowerCase();
  const routeName = `${table}-detail`;
  router.push({
    name: routeName,
    params: { key: result.row_id }
  });
};

const toggleDatabase = (dbValue: string) => {

  if (dbValue === 'all') {
    if (!selectedDatabases.value.includes('all')) {
      selectedDatabases.value = ['all']; // Keep All selected only
    } else {
      selectedDatabases.value = []; // Deselect All
    }
    return;
  }

  const allIndex = selectedDatabases.value.indexOf('all');
  if (allIndex > -1) {
    selectedDatabases.value.splice(allIndex, 1);
  }

  const index = selectedDatabases.value.indexOf(dbValue);
  if (index > -1) {
    selectedDatabases.value.splice(index, 1); // Deselect
  } else {
    selectedDatabases.value.push(dbValue); // Select
  }
};

const resetParams = () => {
  querySequence.value = '';
  matchScore.value = 2;
  mismatchPenalty.value = -0.5;
  gapOpenPenalty.value = -2;
  gapExtendPenalty.value = -1;
  resultsCount.value = 5;
  sequenceTarget.value = 'rna_pesticide';
  selectedDatabases.value = ['all'];
};

const runBlastSearch = async () => {

  if (!querySequence.value.trim()) {
    querySequence.value = 'ATGCGT';
  }
  
  if (selectedDatabases.value.length === 0) {
    error.value = 'Please select at least one database';
    return;
  }

  error.value = '';
  isLoading.value = true;
  blastResults.value = [];
  expandedIndex.value = null;

  try {

    let dbsToSearch = selectedDatabases.value;
    if (dbsToSearch.includes('all')) {
      dbsToSearch = ['sigs', 'migs', 'higs', 'vigs', 'others'];
    }

    const response = await measureAsync('BLAST search', () => runBlastn({
      querySequence: querySequence.value,
      selectedDatabases: dbsToSearch,
      matchScore: matchScore.value,
      mismatchPenalty: mismatchPenalty.value,
      gapOpenPenalty: gapOpenPenalty.value,
      gapExtendPenalty: gapExtendPenalty.value,
      resultsCount: resultsCount.value,
      sequenceTarget: sequenceTarget.value,
    }), {
      metric: 'dataRequest',
      route: '/blast',
      scope: 'blast-page',
      label: 'BLAST search',
      detail: 'blast request completed',
    });

    blastResults.value = response.data || [];
  } catch (err) {
    console.error('BLAST搜索错误:', err);
    error.value = 'Error occurred during BLAST search: ' + ((err as any).response?.data?.error || (err as Error).message || String(err));
  } finally {
    isLoading.value = false;
  }
};
</script>

<style scoped>
.blast-container {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px;
  font-family: Arial, sans-serif;
  font-size: 14px;
  background: linear-gradient(135deg, #f5fff5 0%, #e8f5e9 100%);
  border-radius: 12px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.08);
}

.page-title {
  text-align: center;
  color: #2e7d32;
  margin-bottom: 32px;
  font-weight: 600;
  font-size: 24px;
  text-shadow: 1px 1px 2px rgba(0, 0, 0, 0.1);
}

.search-card {
  display: grid;
  grid-template-columns: 2fr 1fr;
  gap: 32px;
  background: rgba(255, 255, 255, 0.85);
  border-radius: 12px;
  padding: 24px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  margin-bottom: 24px;
  border: 1px solid rgba(46, 125, 50, 0.15);
  backdrop-filter: blur(4px);
}


.query-section {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.input-group {
  width: 100%;
}

.input-label {
  display: block;
  margin-bottom: 8px;
  color: #2e7d32;
  font-weight: 500;
  font-size: 14px;
}

.sequence-input {
  width: 100%;
  padding: 12px;
  border: 1px solid rgba(46, 125, 50, 0.3);
  border-radius: 8px;
  resize: vertical;
  font-size: 14px;
  box-sizing: border-box;
  background: rgba(255, 255, 255, 0.7);
  color: #333;
  transition: all 0.3s ease;
  box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.05);
}

.sequence-input:focus {
  outline: none;
  border-color: #4caf50;
  box-shadow: 0 0 0 2px rgba(76, 175, 80, 0.2);
}

.sequence-input::placeholder {
  font-family: Arial, Helvetica, sans-serif;
  font-weight: 700;
  color: #666;
  opacity: 1;
}

.params-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
  margin-top: 16px;
}

.param-item {
  padding: 16px;
  background: rgba(255, 255, 255, 0.7);
  border: 1px solid rgba(46, 125, 50, 0.2);
  border-radius: 8px;
  transition: all 0.3s ease;
}

.param-item:hover {
  background: rgba(255, 255, 255, 0.9);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
  border-color: rgba(46, 125, 50, 0.3);
}

.target-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

.target-btn {
  padding: 10px 14px;
  text-align: center;
  background: rgba(255, 255, 255, 0.8);
  border: 1px solid rgba(46, 125, 50, 0.3);
  border-radius: 999px;
  cursor: pointer;
  font-size: 14px;
  transition: all 0.3s ease;
  color: #2e7d32;
  font-weight: 500;
}

.target-btn:hover {
  background: rgba(232, 245, 233, 0.9);
  border-color: rgba(46, 125, 50, 0.5);
}

.target-selected {
  background: linear-gradient(135deg, #4caf50 0%, #2e7d32 100%);
  color: #fff;
  border-color: rgba(46, 125, 50, 0.5);
}

.param-label {
  display: block;
  margin-bottom: 8px;
  color: #2e7d32;
  font-size: 14px;
  font-weight: 500;
}

.param-slider {
  width: 100%;
  height: 6px;
  border-radius: 3px;
  background: linear-gradient(90deg, #a5d6a7 0%, #4caf50 50%, #2e7d32 100%);
  outline: none;
}

.param-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #4caf50;
  cursor: pointer;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
  border: 2px solid #fff;
  transition: all 0.2s ease;
}

.param-slider::-webkit-slider-thumb:hover {
  transform: scale(1.1);
  box-shadow: 0 3px 6px rgba(0, 0, 0, 0.3);
  background: #2e7d32;
}

.param-slider::-moz-range-thumb {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #4caf50;
  cursor: pointer;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
  border: 2px solid #fff;
  transition: all 0.2s ease;
}

.param-slider::-moz-range-thumb:hover {
  transform: scale(1.1);
  box-shadow: 0 3px 6px rgba(0, 0, 0, 0.3);
  background: #2e7d32;
}

.results-control {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-top: 8px;
  padding: 16px;
  background: rgba(255, 255, 255, 0.7);
  border: 1px solid rgba(46, 125, 50, 0.2);
  border-radius: 8px;
}

.results-label {
  color: #2e7d32;
  font-size: 14px;
  font-weight: 500;
}

.results-input {
  width: 60px;
  padding: 8px;
  border: 1px solid rgba(46, 125, 50, 0.3);
  border-radius: 6px;
  text-align: center;
  background: rgba(255, 255, 255, 0.9);
  color: #333;
  font-weight: 500;
  transition: all 0.3s ease;
}

.results-input:focus {
  outline: none;
  border-color: #4caf50;
  box-shadow: 0 0 0 2px rgba(76, 175, 80, 0.2);
}

.reset-btn {
  margin-left: auto;
  padding: 8px 16px;
  background: linear-gradient(135deg, #e8f5e9 0%, #c8e6c9 100%);
  border: 1px solid rgba(46, 125, 50, 0.3);
  border-radius: 6px;
  cursor: pointer;
  font-size: 14px;
  color: #2e7d32;
  font-weight: 500;
  transition: all 0.3s ease;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
}

.reset-btn:hover {
  background: linear-gradient(135deg, #c8e6c9 0%, #a5d6a7 100%);
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.1);
  transform: translateY(-1px);
}


.database-section {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.database-title {
  color: #2e7d32;
  font-size: 16px;
  margin: 0;
  padding-bottom: 8px;
  border-bottom: 1px solid rgba(46, 125, 50, 0.2);
  font-weight: 500;
}

.database-buttons {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.db-btn {
  padding: 14px;
  text-align: left;
  background: rgba(255, 255, 255, 0.8);
  border: 1px solid rgba(46, 125, 50, 0.3);
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
  transition: all 0.3s ease;
  color: #2e7d32;
  font-weight: 500;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.03);
}

.db-btn:hover {
  background: rgba(232, 245, 233, 0.9);
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
  border-color: rgba(46, 125, 50, 0.5);
}

.db-selected {
  background: linear-gradient(135deg, #4caf50 0%, #2e7d32 100%);
  color: white;
  font-weight: 500;
  border: 1px solid rgba(46, 125, 50, 0.5);
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.1);
}

.db-selected:hover {
  background: linear-gradient(135deg, #43a047 0%, #1b5e20 100%);
  transform: translateY(-1px);
}


.search-btn {
  display: block;
  margin: 0 auto;
  padding: 14px 32px;
  background: linear-gradient(135deg, #4caf50 0%, #2e7d32 100%);
  color: white;
  border: 1px solid rgba(46, 125, 50, 0.3);
  border-radius: 30px;
  font-size: 16px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.3s ease;
  box-shadow: 0 4px 12px rgba(76, 175, 80, 0.3);
}

.search-btn:hover {
  background: linear-gradient(135deg, #43a047 0%, #1b5e20 100%);
  box-shadow: 0 6px 16px rgba(76, 175, 80, 0.4);
  transform: translateY(-2px);
}

.search-btn:active {
  transform: translateY(0);
  box-shadow: 0 2px 8px rgba(76, 175, 80, 0.3);
}


.results-section {
  margin-top: 32px;
  background: rgba(255, 255, 255, 0.85);
  border-radius: 12px;
  padding: 24px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  border: 1px solid rgba(46, 125, 50, 0.15);
}

.results-section h2 {
  color: #2e7d32;
  margin-bottom: 16px;
  font-size: 20px;
  font-weight: 500;
}

.results-table-container {
  overflow-x: auto;
}

.results-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
  background: rgba(255, 255, 255, 0.7);
  border-radius: 8px;
  overflow: hidden;
}

.results-table th,
.results-table td {
  padding: 12px;
  text-align: left;
  border-bottom: 1px solid rgba(46, 125, 50, 0.1);
}

.results-table th {
  background-color: rgba(232, 245, 233, 0.8);
  font-weight: 600;
  color: #2e7d32;
}

.results-table tbody tr:hover {
  background-color: rgba(232, 245, 233, 0.5);
}

.sequence-cell {
  max-width: 250px;
  word-break: break-all;
}

.id-link {
  color: #2e7d32;
  text-decoration: underline;
  cursor: pointer;
  font-weight: 500;
}

.id-link:hover {
  color: #1b5e20;
}

.detail-btn {
  padding: 4px 12px;
  background: #e8f5e9;
  border: 1px solid #2e7d32;
  border-radius: 4px;
  color: #2e7d32;
  cursor: pointer;
  font-size: 12px;
  transition: all 0.2s;
}

.detail-btn:hover {
  background: #2e7d32;
  color: #fff;
}

.alignment-row {
  background-color: #fafafa !important;
}

.alignment-details {
  padding: 16px;
  border: 1px dashed #ccc;
  border-radius: 4px;
  margin: 8px 0;
}

.stats-row {
  display: flex;
  gap: 24px;
  margin-bottom: 12px;
  font-weight: bold;
  color: #333;
  font-size: 13px;
}

.alignment-viz {
  background: #fff;
  color: #2e7d32;
  padding: 16px;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  overflow-x: auto;
  font-family: 'Courier New', Courier, monospace;
  box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.05);
}

.alignment-viz pre {
  margin: 0;
  line-height: 1.2;
  white-space: pre;
}

.loading,
.error {
  text-align: center;
  padding: 24px;
  margin: 24px 0;
  border-radius: 8px;
  font-weight: 500;
}

.loading {
  background: linear-gradient(135deg, #e8f5e9 0%, #c8e6c9 100%);
  color: #2e7d32;
  border: 1px solid rgba(46, 125, 50, 0.2);
}

.error {
  background: linear-gradient(135deg, #ffebee 0%, #ffcdd2 100%);
  color: #c62828;
  border: 1px solid rgba(198, 40, 40, 0.2);
}


@media (max-width: 768px) {
  .blast-container {
    padding: 16px;
  }
  
  .search-card {
    grid-template-columns: 1fr;
    padding: 16px;
  }
  
  .params-grid {
    grid-template-columns: 1fr;
  }
  
  .results-table {
    font-size: 12px;
  }
  
  .results-table th,
  .results-table td {
    padding: 8px;
  }
  
  .search-btn {
    padding: 12px 24px;
    font-size: 14px;
  }
  
  .results-section {
    padding: 16px;
  }
}
</style>
