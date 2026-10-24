# 论文阅读进行中提示（方案 B · 精简版）

目标：用户上传或打开论文后，能直接看到"这篇正在读、读到哪一步、大概还要多久"。
范围：仅提取（DATA EXTRACTION）侧。零后端改动、零契约改动、零新增模型调用。

## 相对上一版的删减

| 项 | 处置 |
|---|---|
| 关联分析按钮 + 遮罩 | **取消**，`AssociationAnalysis.vue` 与父页面自动预取逻辑都不动 |
| 报告 tab 阶段时间线 | **取消**，保留现有 `123-127` 的一行进度与 Stop 按钮 |
| 独立的 `readerProgress.js` | **合并**进组件，只导出 `describeTask` 供单测，少一个文件 |
| 左栏材料卡片 | 保留（这是"没选中也能看到在跑"的关键） |
| 提取 tab 卡片 | 保留（主视图） |

## 现状

- 左栏卡片 `MaterialPanel.vue:36-37`：一行 `Extraction status: Reading`。
- 提取 tab `AnalysisWorkbenchPage.vue:76`：一行 `{{ status }} {{ stage }}`。
- 数据已经够用：`useReaderTask.js` 每 2s 轮询，任务对象含 `status / stage / progress`；stage 由 worker 写成 `parsing 3/12`、`extracting 0/12 (2 parallel)`、`extracted 5/12`、`finalizing`；progress 5→10→35→35…85→95→100。

## 改动

### 新增 1 个文件

`src/components/AIWorkbench/ReadingProgress.vue`

```vue
props: { task: Object, title: String, compact: Boolean }
emits: ['cancel']
```

- 顶部：`Reading paper`（compact 模式省略标题）。
- 主体：阶段文案 + 进度条（`progress` 为数字用确定值，否则不定）+ `63%`。
- 底部：`Elapsed 2m 14s · updates every 2s`；非 compact 时右侧 `Stop extraction`（调用已有 `reader.cancel(id)`）。
- 同时导出纯函数：

```js
export function describeTask(task) {
  // -> { label, detail, percent, active, terminal, tone }
}
```

映射规则：

| status / stage | label | percent |
|---|---|---|
| `queued` / 无 stage | Waiting for worker | 不定 |
| `parsing X/Y` | Reading PDF · page X of Y | task.progress |
| `extracting X/Y …` / `extracted X/Y` | Extracting records · X/Y windows | task.progress |
| `finalizing` | Finalizing extraction | 95 |
| `done/completed/reviewed` | Extraction complete | 100 |
| `failed` | Extraction failed | 终态 |
| `cancelled` | Extraction cancelled | 终态 |

### 修改 2 处

| 文件 | 改动 |
|---|---|
| `src/components/AIWorkbench/MaterialPanel.vue:36-37` | 在现有状态行下插入 `<ReadingProgress compact :task="readerTasks[material.id]" />`，完成/失败时只显示原有一行文案 |
| `src/pages/Tools/AnalysisWorkbenchPage.vue:76` | 用 `<ReadingProgress :task="currentTask" :title="store.viewedMaterial?.title" @cancel="cancelReader(store.viewingId)" />` 替换这行 `<p role="status">`；`77-78` 的 warning/error banner 保留 |

### 新增 1 个测试

`src/components/AIWorkbench/ReadingProgress.test.js`：`describeTask` 的表格驱动用例（各 stage 文案、百分比、终态）+ 渲染用例（active 时出现计时与 Stop，terminal 时消失）。

## 行为边界

| 场景 | 表现 |
|---|---|
| 刚上传、无 worker | Waiting for worker，不定条 |
| 解析 / 提取 / 收尾 | 文案随 stage 变化，进度条推进 |
| 完成 | 100%，卡片收成一行 `Extraction complete` |
| 失败 / 取消 | 红色终态 + 现有错误 banner + 现有 `Refresh/Continue` 按钮 |
| 轮询出错 | 沿用 `useReaderTask.js:40-43` 的 "temporarily unavailable" 提示，卡片显示最后一次阶段 |
| 单次请求超 90s | 沿用现有 `slowRequestWarning` 文案 |
| 上传后自动生成报告 | 卡片底部提示 "The report will start automatically when reading finishes."（依据 `pendingSubmittedAnalysis`，作为可选 prop `autoReport`） |

## 验收

1. 上传一篇 PDF：左栏卡片立即出现进度条，2s 一次推进；提取 tab 同步。
2. 切到别的材料/报告 tab，左栏那条进度仍在跑。
3. 读完后自动进入报告生成（现有逻辑），卡片显示完成。
4. `npx vitest run` 全绿（基线 119 + 新增用例）。

## 预期工时

1–1.5 小时（组件 + 两处接入 + 测试），联调用现成的 PDF。

## 非目标

- 模型 reasoning 流式输出（方案 A）。
- 报告 tab 阶段时间线。
- 关联分析按钮/遮罩。
- 任何后端、数据库、SSE 契约改动。
