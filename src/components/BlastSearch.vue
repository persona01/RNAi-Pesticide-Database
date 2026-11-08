<template>
  <div class="ui-page">
    <header class="ui-page-header">
      <div class="ui-eyebrow">Tools</div>
      <h1 class="ui-title">BLAST search</h1>
      <p class="ui-lead">
        Match a nucleotide sequence against the RNA pesticide records or their target
        mRNAs, in any subset of the five sections.
      </p>
    </header>

    <div class="search-card">
      <div class="query-section">
        <div class="input-group">
          <label class="input-label" for="blast-query">Query sequence</label>
          <textarea
            id="blast-query"
            v-model="querySequence"
            class="sequence-input ui-mono"
            placeholder="Paste a nucleotide sequence, e.g. ATGCGT..."
            rows="6"
          ></textarea>
        </div>

        <div class="input-group">
          <div class="input-label">Compare against</div>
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
            <div class="param-head">
              <span class="param-label">Match score</span>
              <span class="param-value">{{ matchScore }}</span>
            </div>
            <q-slider v-model="matchScore" :min="1" :max="5" :step="0.5" color="primary" />
          </div>

          <div class="param-item">
            <div class="param-head">
              <span class="param-label">Mismatch penalty</span>
              <span class="param-value">{{ mismatchPenalty }}</span>
            </div>
            <q-slider v-model="mismatchPenalty" :min="-5" :max="0" :step="0.5" color="primary" />
          </div>

          <div class="param-item">
            <div class="param-head">
              <span class="param-label">Gap open penalty</span>
              <span class="param-value">{{ gapOpenPenalty }}</span>
            </div>
            <q-slider v-model="gapOpenPenalty" :min="-10" :max="-1" :step="1" color="primary" />
          </div>

          <div class="param-item">
            <div class="param-head">
              <span class="param-label">Gap extend penalty</span>
              <span class="param-value">{{ gapExtendPenalty }}</span>
            </div>
            <q-slider v-model="gapExtendPenalty" :min="-5" :max="-0.5" :step="0.5" color="primary" />
          </div>
        </div>

        <div class="results-control">
          <label class="input-label" for="blast-count">Results count</label>
          <q-input
            id="blast-count"
            v-model.number="resultsCount"
            type="number"
            dense
            outlined
            class="results-input"
            :min="1"
            :max="100"
          />
          <q-btn flat color="primary" label="Reset" @click="resetParams" />
        </div>
      </div>

      <div class="database-section">
        <div class="input-label">Databases</div>
        <div class="database-buttons">
          <button
            v-for="db in databases"
            :key="db.value"
            type="button"
            @click="toggleDatabase(db.value)"
            :class="['db-btn', selectedDatabases.includes(db.value) ? 'db-selected' : '']"
          >
            {{ db.label }}
          </button>
        </div>
      </div>
    </div>

    <div class="page-actions">
      <q-btn unelevated color="primary" label="Run BLAST search" :loading="isLoading" @click="runBlastSearch" />
    </div>

    <section v-if="blastResults.length > 0" class="results-section">
      <h2 class="results-title">Results</h2>
      <div class="results-table-container">
        <table class="ui-table">
          <thead>
            <tr>
              <th scope="col">Database</th>
              <th scope="col">Sequence ID</th>
              <th scope="col">Matched field</th>
              <th scope="col" class="is-num">Score</th>
              <th scope="col" class="is-num">Identity</th>
              <th scope="col" class="is-num">E-value</th>
              <th scope="col" class="is-action">Alignment</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="(result, index) in blastResults" :key="index">
              <tr>
                <td>{{ result.database }}</td>
                <td>
                  <a class="id-link ui-mono" @click="goToDetail(result)">{{ result.id }}</a>
                </td>
                <td>{{ formatSequenceField(result.sequence_field) }}</td>
                <td class="is-num">{{ result.score }}</td>
                <td class="is-num">{{ result.identity }}%</td>
                <td class="is-num ui-mono">{{ result.evalue }}</td>
                <td class="is-action">
                  <q-btn
                    flat
                    dense
                    color="primary"
                    size="sm"
                    :label="expandedIndex === index ? 'Hide' : 'Alignment'"
                    @click="toggleExpand(index)"
                  />
                </td>
              </tr>

              <tr v-if="expandedIndex === index" class="alignment-row">
                <td colspan="7">
                  <div class="alignment-details">
                    <div class="stats-row">
                      <span>Matches: <b>{{ result.matches }}</b></span>
                      <span>Gaps: <b>{{ result.gaps }}</b></span>
                      <span>Length: <b>{{ result.alignment_length }}</b></span>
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
    </section>

    <StatePanel
      v-else-if="isLoading"
      variant="loading"
      class="q-mt-lg"
      message="Running BLAST against the selected sections..."
    />
    <StatePanel v-else-if="error" variant="error" class="q-mt-lg" :message="error" />
    <StatePanel
      v-else
      variant="empty"
      class="q-mt-lg"
      title="No search yet"
      message="Paste a sequence above and run a search. Hits appear here with score, identity and an expandable alignment."
    />
  </div>
</template>

<script setup lang="ts">
import { ref, reactive } from 'vue';
import { useRouter } from 'vue-router';
import { runBlastn } from '../api/api';
import { measureAsync } from 'src/utils/perfTracker.js'
import StatePanel from 'src/components/ui/StatePanel.vue';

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
.search-card {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
  gap: 32px;
  padding: 24px;
  background: var(--ui-surface);
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius);
  box-shadow: var(--ui-shadow-sm);
}

.query-section {
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.input-label {
  display: block;
  margin-bottom: 8px;
  color: var(--ui-text);
  font-size: 0.86rem;
  font-weight: 600;
}

.input-group {
  width: 100%;
}

.sequence-input {
  width: 100%;
  padding: 12px 14px;
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius);
  background: var(--ui-surface);
  color: var(--ui-text);
  font-size: 0.95rem;
  line-height: 1.6;
  resize: vertical;
}

.sequence-input:focus {
  outline: none;
  border-color: var(--ui-primary);
  box-shadow: 0 0 0 3px var(--ui-primary-tint);
}

.sequence-input::placeholder {
  color: var(--ui-text-soft);
  opacity: 1;
}

.target-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.target-btn {
  padding: 8px 14px;
  border: 1px solid var(--ui-border);
  border-radius: 999px;
  background: var(--ui-surface);
  color: var(--ui-text-muted);
  cursor: pointer;
  font: inherit;
  font-size: 0.86rem;
  font-weight: 600;
}

.target-btn:hover {
  border-color: var(--ui-primary-line);
  background: var(--ui-primary-tint);
}

.target-selected {
  border-color: var(--ui-primary);
  background: var(--ui-primary);
  color: #fff;
}

.params-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.param-item {
  padding: 14px 16px;
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius);
  background: var(--ui-surface);
}

.param-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.param-label {
  color: var(--ui-text-muted);
  font-size: 0.86rem;
  font-weight: 600;
}

.param-value {
  color: var(--ui-primary-dark);
  font-family: var(--ui-font-mono);
  font-size: 0.9rem;
  font-variant-numeric: tabular-nums;
}

.results-control {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius);
}

.results-control .input-label {
  margin-bottom: 0;
}

.results-input {
  width: 96px;
}

.database-section {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.database-buttons {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.db-btn {
  padding: 11px 14px;
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius);
  background: var(--ui-surface);
  color: var(--ui-text-muted);
  cursor: pointer;
  font: inherit;
  font-size: 0.9rem;
  font-weight: 600;
  text-align: left;
}

.db-btn:hover {
  border-color: var(--ui-primary-line);
  background: var(--ui-primary-tint);
}

.db-selected {
  border-color: var(--ui-primary);
  background: var(--ui-primary);
  color: #fff;
}

.db-selected:hover {
  background: var(--ui-primary-dark);
}

.page-actions {
  display: flex;
  gap: 12px;
  margin-top: 20px;
}

.results-section {
  margin-top: 32px;
  padding: 24px;
  background: var(--ui-surface);
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius);
  box-shadow: var(--ui-shadow-sm);
}

.results-title {
  margin: 0 0 16px;
  color: var(--ui-text);
  font-size: 1.1rem;
  font-weight: 700;
}

.results-table-container {
  overflow-x: auto;
}

.id-link {
  color: var(--ui-primary);
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 2px;
}

.id-link:hover {
  color: var(--ui-primary-dark);
}

.alignment-row {
  background: #f8fbf8;
}

.alignment-details {
  padding: 8px 0;
}

.stats-row {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  margin-bottom: 12px;
  color: var(--ui-text-muted);
  font-size: 0.86rem;
}

.alignment-viz {
  padding: 14px 16px;
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius);
  background: var(--ui-surface);
  overflow-x: auto;
}

.alignment-viz pre {
  margin: 0;
  color: var(--ui-text);
  font-family: var(--ui-font-mono);
  font-size: 0.85rem;
  line-height: 1.5;
  white-space: pre;
}

@media (max-width: 900px) {
  .search-card {
    grid-template-columns: 1fr;
    padding: 18px;
  }

  .params-grid {
    grid-template-columns: 1fr;
  }
}
</style>
