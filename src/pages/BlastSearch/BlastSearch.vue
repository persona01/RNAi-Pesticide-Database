<template>
  <div>
    <BlastSearch />
  </div>
</template>

<script setup lang="ts">
import BlastSearch from 'src/components/BlastSearch.vue';

import { ref, reactive } from 'vue';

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

// 运行BLAST搜索（实际项目中需对接后端API）
const runBlastSearch = () => {
  // 验证输入
  if (!querySequence.value.trim()) {
    alert('Please enter a query sequence');
    return;
  }
  if (selectedDatabases.value.length === 0) {
    alert('Please select at least one database');
    return;
  }

  // 构建请求参数
  const searchParams = {
    query: querySequence.value,
    params: {
      match: matchScore.value,
      mismatch: mismatchPenalty.value,
      gapOpen: gapOpenPenalty.value,
      gapExtend: gapExtendPenalty.value
    },
    databases: selectedDatabases.value,
    resultsCount: resultsCount.value
  };

  // 模拟API调用
  console.log('Running BLAST search with params:', searchParams);

  // 实际场景中使用fetch/axios调用后端
  // fetch('/api/blast', { method: 'POST', body: JSON.stringify(searchParams) })

  // 同时从本地数据源获取RNA序列数据进行比对
  loadLocalDataForBlast();
};

// 从本地数据源加载数据用于BLAST比对
const loadLocalDataForBlast = async () => {
  try {
    // 这里应该从SIGS.csv, MIGS.csv, HIGS.csv, VIGS.csv, OTHERS.csv中加载RNA序列
    // 并将其转换为BLAST可识别的格式
    console.log('Loading local data for BLAST from selected databases:', selectedDatabases.value);

    // 示例：加载SIGS数据
    if (selectedDatabases.value.includes('sigs')) {
      console.log('Loading SIGS data...');
      // 实际实现中需要使用PapaParse等库解析CSV文件
      // 从 /data/SIGS.csv 加载 "RNA Sequence" 字段数据
    }

    // 示例：加载MIGS数据
    if (selectedDatabases.value.includes('migs')) {
      console.log('Loading MIGS data...');
      // 实际实现中需要使用PapaParse等库解析CSV文件
      // 从 /data/MIGS.csv 加载 "RNA Sequence" 字段数据
    }

    // 示例：加载HIGS数据
    if (selectedDatabases.value.includes('higs')) {
      console.log('Loading HIGS data...');
      // 实际实现中需要使用PapaParse等库解析CSV文件
      // 从 /data/HIGS.csv 加载 "RNA Sequence" 字段数据
    }

    // 示例：加载VIGS数据
    if (selectedDatabases.value.includes('vigs')) {
      console.log('Loading VIGS data...');
      // 实际实现中需要使用PapaParse等库解析CSV文件
      // 从 /data/VIGS.csv 加载 "RNA Sequence" 字段数据
    }

    // 示例：加载Others数据
    if (selectedDatabases.value.includes('others')) {
      console.log('Loading Others data...');
      // 实际实现中需要使用PapaParse等库解析CSV文件
      // 从 /data/OTHERS.csv 加载 "RNA Sequence" 字段数据
    }
  } catch (error) {
    console.error('Error loading local data for BLAST:', error);
  }
};
</script>

<style scoped>
.blast-container {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px;
  font-family: Arial, sans-serif;
  font-size: 14px; /* 统一字体大小 */
}

.page-title {
  text-align: center;
  color: #000; /* 黑白配色 */
  margin-bottom: 32px;
  font-weight: 600;
  font-size: 24px; /* 减小标题字体大小 */
}

.search-card {
  display: grid;
  grid-template-columns: 2fr 1fr;
  gap: 32px;
  background: #fff;
  border-radius: 8px;
  padding: 24px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
  margin-bottom: 24px;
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
  color: #000; /* 黑白配色 */
  font-weight: 500;
  font-size: 14px; /* 统一字体大小 */
}

.sequence-input {
  width: 100%;
  padding: 12px;
  border: 1px solid #000; /* 黑白配色 */
  border-radius: 4px;
  resize: vertical;
  font-family: monospace;
  font-size: 14px;
  box-sizing: border-box;
  background: #fff; /* 白色背景 */
  color: #000; /* 黑色文字 */
}

.params-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
  margin-top: 16px;
}

.param-item {
  padding: 12px;
  background: #fff; /* 白色背景 */
  border: 1px solid #000; /* 黑白配色 */
  border-radius: 4px;
}

.param-label {
  display: block;
  margin-bottom: 8px;
  color: #000; /* 黑白配色 */
  font-size: 14px;
}

.param-slider {
  width: 100%;
  accent-color: #000; /* 黑白配色 */
}

.results-control {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-top: 8px;
}

.results-label {
  color: #000; /* 黑白配色 */
  font-size: 14px;
}

.results-input {
  width: 60px;
  padding: 6px;
  border: 1px solid #000; /* 黑白配色 */
  border-radius: 4px;
  text-align: center;
  background: #fff; /* 白色背景 */
  color: #000; /* 黑色文字 */
}

.reset-btn {
  margin-left: auto;
  padding: 6px 12px;
  background: #fff; /* 白色背景 */
  border: 1px solid #000; /* 黑白配色 */
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
  color: #000; /* 黑色文字 */
  transition: background 0.2s;
}

.reset-btn:hover {
  background: #f0f0f0; /* 浅灰色悬停效果 */
}

/* 数据库选择区域样式 */
.database-section {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.database-title {
  color: #000; /* 黑白配色 */
  font-size: 16px;
  margin: 0;
  padding-bottom: 8px;
  border-bottom: 1px solid #000; /* 黑白配色 */
}

.database-buttons {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.db-btn {
  padding: 12px;
  text-align: left;
  background: #fff; /* 白色背景 */
  border: 1px solid #000; /* 黑白配色 */
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
  transition: all 0.2s;
  color: #000; /* 黑色文字 */
}

.db-btn:hover {
  background: #f0f0f0; /* 浅灰色悬停效果 */
}

.db-selected {
  background: #000; /* 黑色背景 */
  color: #fff; /* 白色文字 */
  font-weight: 500;
}

/* 搜索按钮样式 */
.search-btn {
  display: block;
  margin: 0 auto;
  padding: 12px 24px; /* 中等程度放大按钮 */
  background: #fff; /* 白色背景 */
  color: #000; /* 黑色文字 */
  border: 1px solid #ccc; /* 灰色边框 */
  border-radius: 20px; /* 大弧度圆角 */
  font-size: 16px; /* 增大字体大小 */
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1); /* 添加阴影 */
}

.search-btn:hover {
  background: #f5f5f5; /* 悬停时的浅灰色背景 */
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.15); /* 悬停时增强阴影 */
}

/* 响应式适配 */
@media (max-width: 768px) {
  .search-card {
    grid-template-columns: 1fr;
  }
  .params-grid {
    grid-template-columns: 1fr;
  }
}
</style>
