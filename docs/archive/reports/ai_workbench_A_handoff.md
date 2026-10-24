# 子规划 A：工作台前端与材料生命周期交付

日期：2026-09-14。范围：架构规划第 13 节子规划 A。前端与 fixture 链已实现；真实数据库/Reader/模型报告不在本次验收结论内。

## 入口与演示

- 工作台：`http://localhost:8100/#/ai-workbench`。
- 多材料交互示例：`http://localhost:8100/#/ai-workbench?fixture=1`。
- C 的论文/序列契约示例：`http://localhost:8100/#/ai-workbench?fixture=contract`。
- 示例均明确标记合成数据，禁用真实 PDF 上传，不把示例材料或报告写入数据库。浏览器刷新重新加载初始示例；页面内保存/重载仅验证交互。
- 普通模式使用服务端保存的工作台、材料、局部请求和报告；localStorage 仅保存最后工作台 ID，网络布局沿用 C 的按 report ID 存储。
- 旧 `/AI_article_search`、`/assistant`、`/reference-extraction` 路由保留。AI 菜单显示工作台；工作台内隐藏 ChatWidget。

## A 的文件

- 页面：`src/pages/Tools/AnalysisWorkbenchPage.vue`。
- 状态：`src/stores/analysisWorkbench.js`。
- API：`src/api/workbench.js`。
- Reader 轮询：`src/composables/useReaderTask.js`。
- 材料、报告和侧栏：`src/components/AIWorkbench/MaterialPanel.vue`、`AnalysisReport.vue`、`EvidenceDrawer.vue`。
- 导入和展示适配：同目录 `materialImport.js`、`reportView.js`、`fixtures.js`、`contractFixture.js`。
- 局部修改：`src/composables/useAiChatStream.js`、`src/router/routes.js`、`src/layouts/MainLayout.vue`。
- 测试：工作台组件、store、Reader 与 SSE composable 的 scoped Vitest 文件；`scripts/testing/check_workbench_frontend.mjs`。

未修改 B 的后端或 C 的 DataAssociation 文件。原工作树已有路由、布局和其他模块改动均保留；本文不是其变更记录。

## 行为与契约

1. `saved`、`selection`、`viewingId` 和 `selectedEvidenceIds` 独立。选择局部请求自动选中材料；取消材料同时取消其请求。改标题不标记报告过期，改已选来源或请求会标记。
2. 保存携带 `expected_revision`。409 revision 冲突保留本地编辑；请求期间的新编辑不会被旧响应覆盖。上传返回的 submission 引用立即保存，若已有保存请求则等待其结束后保存最新状态。
3. Reader 保留 `submissionId` 与 `completedSubmissionId`，停止观察或离开工作台不调用 cancel；显式取消后继续核对真正终态。支持 `done/reviewed/completed` 成功状态。权限错误停止轮询；短暂连接错误不被解释成提取失败。
4. 所有工作台/Reader 请求及报告 SSE 携带 `X-AI-Article-Search-Session`。Axios 使用 `/ai/workspaces`，原生 SSE 使用 `/api/ai/chat/stream`。PDF source 通过授权 blob 请求传入现有 viewer，不把身份放进 URL。
5. 表格 source 使用 `{sheet, columns, rows:[{row_number,cells:[{column_number,value}]}],column_mapping}`，映射值为显式选择的 1 起始列号；B 当前 normalize_table 已支持。保留空值、原始值和行列坐标。XLSX 只读一个用户选定工作表的已存结果。
6. 文本/序列使用 `raw_text`。预览显示序列长度、非法/歧义字符以及 GC 分母，仅对预览去空白/改大写，不进行 U/T 替换。用户可编辑材料原文、标题、局部请求和表格映射。
7. 创建报告前保存并展示输入确认；未完成的真实 PDF 阻止启动。创建请求只传 revision、材料/请求 ID 和总请求。输入签名在 POST 前固定；离开页面后不会启动迟到的报告请求。
8. SSE 透传 metadata，流结束后按预先创建的 report ID 读取结构化结果；不会把 SSE 的结束标志当成科研报告完成。中断/取消保留历史报告，可重新读取状态或创建新报告。普通聊天 payload/header 保持兼容。
9. 报告正文、C 网络图和详情共用 evidence_index；C 的 `add-comparison` 事件经证据索引核对后转为数据库材料引用。只点击证据或拖图不会改变下一次 selection。C 的证据 `content.data`、阳性依据、参数和执行记录可以展示。
10. C 的 graph view 必须同时收到 `network` 和 `evidence_index`；只传节点/边会被 C 视为缺少合法引用。`reportId` 用于布局保存，原始报告不写入布局。假设默认隐藏，异常图仍保留列表。

## 本次验证

### 单元/状态测试

以下 10 个前端文件共 67 项通过，退出码 0：

```text
npx vitest run src/stores/__tests__/analysisWorkbench.test.js src/composables/__tests__ src/components/AIWorkbench src/contracts/__tests__/sseParser.test.js src/contracts/__tests__/assistantV2.test.js src/components/AIassistant/__tests__/assistantResponseAdapter.test.js src/components/AIArticleSearch/__tests__/aiReaderResultAdapter.test.js
```

覆盖：保存冲突/等待保存、请求中编辑、迟到报告响应、快照与过期判断、Reader 引用保留/取消/停止观察、SSE metadata/截断/取消、导入限额/原始值/列映射/序列字符、C 的真实契约 fixture 适配。

### 浏览器连通

```text
node scripts/testing/check_workbench_frontend.mjs http://localhost:8100 <截图输出目录>
```

隔离 Chrome profile 下通过，退出码 0。验证五段报告、图/正文/详情联动、假设隐藏、真实鼠标拖节点、按报告固定/重置布局、独立材料选择、新快照、窄屏材料抽屉；并通过浏览器 HTTP 拦截模拟一次上传、状态轮询、显式取消、保存/刷新、SSE 后 GET 恢复及不同 session 的 404。另加载 C 的原始 report fixture 验证阳性依据展示。

所有 `/api` 均在这些浏览器接口测试中模拟；真实后端调用数为 0。未运行模型、数据库迁移或真实 PDF 提取。

相关新增/修改文件 ESLint 通过，退出码 0。后端测试组 ID：无；数据库测试组：无；全套测试未运行。只验证 A 的相关前端范围，不作发布验收或科研有效性结论。

## B/C 合并时仍需核对

- **真实论文报告就绪状态**：本次读取到 `backend/workers/ai_article_search_worker.py` 写入 Reader 终态 `done`，而 `backend/services/workbench/service.py` 的报告创建要求材料和实体状态 `completed`。B 需要按 Reader 真实状态规范化或兼容，否则已提取论文仍会返回 `MATERIALS_NOT_READY`。A 已区分此错误与 revision 冲突，不会误锁保存。
- C 的合成案例 row ID 为 `fixture-1`；B 的真实案例查询要求正整数 ID。这是演示数据，不应提交到真实工作台；真实 evidence locator 必须提供可验证的数据库行号。
- 尚未执行一次真实数据库保存、授权 source 下载和模型报告。待 B 完成状态接点并启动服务后，使用一份已成功提取论文完成规划中的单样例真实联调。
- 当前复用的 PDF viewer 未提供外部跳页接口，因此来源侧栏显示页码/定位并打开原 PDF，用户通过 viewer 页码控件定位。
