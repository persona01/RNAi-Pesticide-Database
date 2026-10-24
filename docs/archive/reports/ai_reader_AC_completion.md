# A / C 补完交接（2026-09-08）

范围：执行已确认的 A/C 补完规划，复用已有变量、身份和合同；不新增/修改测试或冻结样例，不做全库迁移或部署。

## 实现

- A：同次提取补齐来源支持的 publication、实验、处理/对照、测量注释、作者陈述与 unresolved；测量值只从最终记录继承。保持原表格投影，实验情境贯通 CPR → condition/outcome → EvidenceUnit → 前端。
- 图：统一四种长节点名并升级现有 graph_schema_version；原业务 ID 与谓词不变。查询捕获实际节点、边、build_id，网络读取保存快照并显示方向。
- C：生产三角色复用既有模型网关，模型只输出草案和声明，身份/修订/预算由服务端控制。支持独立多假设、明确版本修订、动态跨 Agent/图/工具请求及反馈；无新增固定轮数变量。
- 单一来源：预算/时间由 run 提供；工具结果由请求提供；生产研究对象由共享对象历史提供。图请求只来自 Organization.query_intents，非图请求复用 AgentOutput.requests / ResearchRequest。
- 展示：始终使用受控 ResearchRunView；保留实验/对照、测量来源身份，支持已完成外检/工具证据引用和原文定位。模型/内部请求原文不透传前端。

## 已有检查（仅相关组）

| 检查 | 结果 | 退出码 |
|---|---|---|
| reader_core + fact_graph_core + research_b_core + research_c_core + v16_graph | 293 passed，23 subtests passed，12 failed | 1 |
| research_c_core + fact_graph_postgres + research_b_postgres | 68 passed，3 failed | 1 |
| 前端 ResearchRun + Reader adapter | 20 passed | 0 |
| 最终 research_c_core + fact_graph_postgres | 65 passed | 0 |
| 最终 research_b_core + v16_graph | 122 passed，1 项旧节点名断言失败 | 1 |
| 前端生产构建、相关前端静态检查 | passed | 0 |
| 相关 Python 模块编译、git diff 空白检查 | passed | 0 |

12 项失败：4 项固定旧提取 prompt/版本/字段/长度断言；7 项旧短节点名及旧 golden 图断言（含 5 个子测试）；1 项 B 查询按旧 variant 节点名取期望集合。3 项 PostgreSQL 失败均在研究 API 旧返回结构断言（原始查询 result 计数、内部状态与公开响应整体相等）；事实图 PostgreSQL 组通过。未改测试以掩盖差异，未运行全量套件。

独立内存贯通检查通过：上下文提取合并 → 原表格不变 → 重复图编译一致 → 查询 → 公开界面，保留处理/对照与数值时点，产生 12 个实际节点、11 条实际边。新路径未创建测试文件或修改测试样例。

模型路径检查：使用既有配置的真实模型和合成证据（不写生产研究运行）验证。首次尝试证据组织成功并声明比较请求，比较输出被校验拒绝，运行如实失败且未发布无效对象。另一次隔离调用中真实比较成功并主动请求假设，真实假设角色发布两个独立假设及一个方向，运行成功；此检查不构成科研结论，也不声称模型输出永不失败。

最终边界修正：运行字段在 Content 校验前由服务端绑定，不要求模型生成 request/intent ID；发送给模型的 schema 与导出 schema 由同一 Content 合同派生。handler 读取本次已扣费的当前 run，不读取上一步预算。内存检查验证两条无模型身份的图意图获得独立服务端 ID；动态外检完成后回到比较角色，analysis 从 revision 1 修订为 2，引用外部来源且不伪造 Evidence Unit，request 只保留发布回执。

历史交接文件中的固定两轮、离线默认、旧图名称说明保留为历史记录，以本次补完说明为准。
