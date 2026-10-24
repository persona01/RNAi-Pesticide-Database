# AI 工作台真实接入联调记录（2026-09-14）

## 结论

三个子规划的代码和 fixture 链路已经存在，报告契约与 V16 工具契约的定向测试通过；但主规划尚未达到“论文输入 → Reader 结果 → 阳性案例查询 → 三问题报告 → 证据网络图”的真实闭环。本次联调成功触达 DeepSeek，数据库连接在运行环境中不可用，因此没有把模拟数据误报为真实端到端结果。

## 测试输入

- 论文：`test/AI_reader_test/9.pdf`，10 页，3,524,670 bytes。
- 题名：*Threonyl-tRNA synthetase gene, a potential target for RNAi-based control of three rice planthoppers*。
- DOI：`10.1002/ps.7078`。
- 三个请求（同一论文上下文分别发送）：
  1. 提取靶标、RNA 类型、实验对象、药效终点和一个关键条件。
  2. 交叉分析时应核对哪些序列、物种和实验条件？数据库空结果如何解释？
  3. 提出三个递送与药效的可验证分析方法，区分事实和假设。

本轮模型探针把论文题名、DOI 和问题作为上下文发送；没有在数据库不可用时伪造 Reader 上传、阳性案例或报告结果。

## 真实运行结果

| 链路 | 结果 | 说明 |
|---|---|---|
| DeepSeek 接入 | 3/3 返回 HTTP 200 | 当前请求 `max_tokens=500`；三次均 `finish_reason=length`，`message.content` 为空，仅有 `reasoning_content`。模型可达，但当前网关不能把这种响应转成报告。 |
| PostgreSQL | 不可用 | 配置地址 `127.0.0.1:5432` 拒绝连接；Docker 和本机 PostgreSQL 服务均不可用。 |
| Flask 导入 | 成功 | 应用模块可导入；带有效会话访问工作区返回 503 `WORKBENCH_UNAVAILABLE`，说明失败发生在存储层。 |
| Reader/报告/SSE | 未执行 | 没有数据库、迁移和 Reader 记录，故没有发生论文写入、阳性案例查询、报告持久化或 SSE 完整运行。 |
| 定向契约测试 | 通过 | `workbench_report`：114 passed；`workbench_v16`：48 passed；两个命令均 exit code 0。 |

## 按主规划需要补完的部分

### P0：必须先修复，才能进行真实闭环

1. **恢复数据库运行条件并执行迁移**：启动 PostgreSQL，运行 `scripts/maintenance/init_ai_workbench_schema.py`，准备一个真实 Reader 完成记录和至少一个正整数阳性案例 ID。当前接口会在存储层直接返回 503。
2. **统一 Reader 完成状态**：Reader worker 写入 `status='done'`、`stage='completed'`，而工作台只接受 `status='completed'`。[service.py](../backend/services/workbench/service.py#L139) 和 [materials.py](../backend/services/workbench/materials.py#L207) 会把真实完成论文判为未就绪。应集中实现一个 canonical readiness predicate，而不是在各处写字符串比较。
3. **统一报告 ID 与执行 ID**：`create_report` 生成 `snapshot.report_id`，SSE 在 [ai_routes.py](../backend/api/ai_routes.py#L90) 另生成 `request_id`；[report.py](../backend/services/workbench/report.py#L98) 又强制两者相等。真实工作流会在组装报告时失败。应把 `report_id` 作为工作流结果的业务关联 ID，另保留独立的 transport/execution ID。
4. **修复推理模型空正文处理**：[llm_gateway.py](../backend/services/v16/llm_gateway.py#L138) 只读取 `message.content` 并立即 `len/json.loads`，没有处理 `reasoning_content`、空正文或 `finish_reason='length'`。应增加预算、重试和明确的 `V16_LLM_EMPTY_CONTENT` 错误；不得把空正文当作科学报告。

### P1：数据库恢复后必须实测

- 用随机会话上传上述 PDF，轮询 Reader 直到 canonical completed，并验证 source 下载、实体提取版本和 owner 隔离。
- 保存包含论文、序列/表格阳性案例和三个请求的 workspace；实际调用 `material_evidence_query`、`sequence_similarity_search`、`table_summary`，核对每个 evidence ID 能回溯到数据库行或 Reader 片段。
- 运行一次 V16 报告，检查五个报告部分、`supported/partial/insufficient_evidence` 状态、引用覆盖、阳性案例参照和可拖拽网络图 endpoint 是否均来自同一份冻结 snapshot。
- 验证数据库空结果时输出“未检出/未覆盖”，而不是“阴性”；验证脱靶、递送和药效结论都区分事实、推断和待验证方法。

### P2：科学有效性核验

- 由 RNA 农药研究者盲评三个问题的靶标、序列、物种、递送和药效结论；至少记录事实准确率、证据可追溯率、条件遗漏率和无依据结论率。
- 用一个已知阳性案例和一个无匹配案例做对照，检查报告是否能保持“阳性参照支持”与“数据库没有证据”的边界。

## 三个子规划的完成度

- **A（统一工作台前端）**：页面、工作区状态、模态输入、请求绑定和 fixture 测试已具备；真实 API、Reader 会话和数据库未验证。
- **B（V16 工具与运行时）**：工具白名单、证据包和图谱契约的定向测试已通过；真实数据库查询和真实模型 JSON 输出被上述 P0 阻断。
- **C（报告与证据图）**：报告组装、证据索引和网络图契约测试已通过；真实阳性案例、真实 Reader 片段和前端图谱渲染尚未联调。

## 数据库恢复后的最小复测顺序

1. 迁移并导入一条 Reader 完成记录和一条阳性案例。
2. 以一个随机 session 上传/选择 `9.pdf`，确认 source 与实体版本。
3. 创建一个 workspace，挂载论文、序列/案例和三个请求。
4. 只运行一次报告，保存 SSE 事件、报告 JSON、evidence index 和 network payload。
5. 人工核对三问是否分别引用正确证据，再决定是否扩大测试集。

