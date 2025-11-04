<template>
  <div class="blast-container">
    <h1 class="page-title">BLAST Search Tool</h1>

    <div class="search-card">
      <!-- 左侧查询区域 -->
      <div class="query-section">
        <!-- 查询序列输入 -->
        <div class="input-group">
          <label class="input-label">Query Sequence:</label>
          <textarea
            v-model="querySequence"
            class="sequence-input"
            placeholder="Enter nucleotide or amino acid sequence (e.g., ATGCGT..."
            rows="6"
          ></textarea>
        </div>

        <!-- 参数设置区域 -->
        <div class="params-grid">
          <!-- 匹配得分 -->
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

          <!-- 错配惩罚 -->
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

          <!-- 缺口开放惩罚 -->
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

          <!-- 缺口延伸惩罚 -->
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

        <!-- 结果数量设置 -->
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

      <!-- 右侧数据库选择 -->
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

    <!-- 运行搜索按钮 -->
    <button @click="runBlastSearch" class="search-btn">Run BLAST Search</button>

    <!-- 结果展示区域 -->
    <div v-if="blastResults.length > 0" class="results-section">
      <h2>BLAST Results</h2>
      <div class="results-table-container">
        <table class="results-table">
          <thead>
            <tr>
              <th>Database</th>
              <th>Sequence ID</th>
              <th>Sequence</th>
              <th>Identity (%)</th>
              <th>E-value</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(result, index) in blastResults" :key="index">
              <td>{{ result.database }}</td>
              <td>{{ result.id }}</td>
              <td class="sequence-cell">{{ result.sequence }}</td>
              <td>{{ result.identity }}</td>
              <td>{{ result.evalue }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 加载状态 -->
    <div v-if="isLoading" class="loading">
      <p>Loading and processing data...</p>
    </div>

    <!-- 错误信息 -->
    <div v-if="error" class="error">
      <p>Error: {{ error }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive } from 'vue';
import Papa from 'papaparse';

// 响应式状态管理
const querySequence = ref(''); // 查询序列
const matchScore = ref(2); // 匹配得分
const mismatchPenalty = ref(-0.5); // 错配惩罚
const gapOpenPenalty = ref(-2); // 缺口开放惩罚
const gapExtendPenalty = ref(-1); // 缺口延伸惩罚
const resultsCount = ref(5); // 结果数量
const databases = reactive([
  { label: 'SIGS', value: 'sigs' },
  { label: 'MIGS', value: 'migs' },
  { label: 'HIGS', value: 'higs' },
  { label: 'VIGS', value: 'vigs' },
  { label: 'Others', value: 'others' }
]); // 数据库列表 (使用项目中的五个数据源)
const selectedDatabases = ref<string[]>([]); // 选中的数据库
const blastResults = ref([]); // BLAST搜索结果
const isLoading = ref(false); // 加载状态
const error = ref(''); // 错误信息

// 切换数据库选择状态
const toggleDatabase = (dbValue: string) => {
  const index = selectedDatabases.value.indexOf(dbValue);
  if (index > -1) {
    selectedDatabases.value.splice(index, 1); // 取消选择
  } else {
    selectedDatabases.value.push(dbValue); // 选中
  }
};

// 重置参数到默认值
const resetParams = () => {
  querySequence.value = '';
  matchScore.value = 2;
  mismatchPenalty.value = -0.5;
  gapOpenPenalty.value = -2;
  gapExtendPenalty.value = -1;
  resultsCount.value = 5;
  selectedDatabases.value = [];
};

// 简单的序列比对算法（用于演示）
const simpleSequenceAlignment = (query: string, subject: string) => {
  // 这里实现一个简单的序列比对算法
  // 实际应用中可以使用更复杂的算法或集成NCBI BLAST
  
  // 简单的匹配计算
  let matches = 0;
  const minLength = Math.min(query.length, subject.length);
  
  for (let i = 0; i < minLength; i++) {
    if (query[i] === subject[i]) {
      matches++;
    }
  }
  
  const identity = (matches / minLength) * 100;
  // 简化的E-value计算（仅用于演示）
  const evalue = Math.pow(10, -identity / 10);
  
  return {
    identity: identity.toFixed(2),
    evalue: evalue.toExponential(2)
  };
};

// 从CSV数据中提取RNA序列
const extractRNASequences = (data: any[], dbName: string) => {
  return data
    .filter(item => item['RNA Sequence'] && item['RNA Sequence'].trim() !== '')
    .map((item, index) => ({
      id: item['ID'] || `${dbName}-${index}`,
      sequence: item['RNA Sequence'],
      database: dbName
    }));
};

// 运行BLAST搜索
const runBlastSearch = async () => {
  // 验证输入
  if (!querySequence.value.trim()) {
    error.value = 'Please enter a query sequence';
    return;
  }
  
  if (selectedDatabases.value.length === 0) {
    error.value = 'Please select at least one database';
    return;
  }

  error.value = '';
  isLoading.value = true;
  blastResults.value = [];

  try {
    // 存储所有序列数据
    const allSequences = [];
    
    // 从选定的数据库加载数据
    for (const db of selectedDatabases.value) {
      let fileName = '';
      switch (db) {
        case 'sigs':
          fileName = 'SIGS.csv';
          break;
        case 'migs':
          fileName = 'MIGS.csv';
          break;
        case 'higs':
          fileName = 'HIGS.csv';
          break;
        case 'vigs':
          fileName = 'VIGS.csv';
          break;
        case 'others':
          fileName = 'OTHERS.csv';
          break;
      }

      // 加载CSV文件
      const response = await fetch(`/data/${fileName}`);
      const csvText = await response.text();
      
      // 解析CSV数据
      const parsedData = await new Promise((resolve, reject) => {
        Papa.parse(csvText, {
          header: true,
          skipEmptyLines: true,
          complete: (results) => resolve(results.data),
          error: (error) => reject(error)
        });
      });
      
      // 提取RNA序列
      const sequences = extractRNASequences(parsedData as any[], db);
      allSequences.push(...sequences);
    }

    // 对每个序列执行比对
    const results = [];
    for (const sequence of allSequences) {
      const alignment = simpleSequenceAlignment(querySequence.value, sequence.sequence);
      results.push({
        ...sequence,
        identity: alignment.identity,
        evalue: alignment.evalue
      });
    }

    // 按E-value排序并限制结果数量
    results.sort((a, b) => parseFloat(a.evalue) - parseFloat(b.evalue));
    blastResults.value = results.slice(0, resultsCount.value);
  } catch (err) {
    console.error('BLAST搜索错误:', err);
    error.value = 'Error occurred during BLAST search: ' + (err as Error).message;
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

/* 查询区域样式 */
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
  font-family: monospace;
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
  -webkit-appearance: none;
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

/* 数据库选择区域样式 */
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

/* 搜索按钮样式 */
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

/* 结果展示区域 */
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
  font-family: monospace;
  max-width: 300px;
  word-break: break-all;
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

/* 响应式适配 */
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