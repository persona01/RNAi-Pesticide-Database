# 后端文件分类

日期：2026-06-09

范围：`backend/`，但排除 `backend/backend_operator/`。`backend/backend_operator/` 视为数据库维护面，本次清理计划有意不修改该目录。

## 必须保留的后端行为

- Flask 运行入口和部署启动流程。
- Vue 前端使用的 data/search/stats/sequence/export API。
- AI assistant v2 SSE 链路：路由、合约、规划、守卫、执行、答案合成和前端响应兼容。
- AI article search 链路：上传路由、队列数据库、worker、PDF 解析器、LLM 抽取、schema 映射和任务取消。
- PostgreSQL 数据访问、schema registry、搜索索引和表元数据。
- AI index 缓存加载和可复现的索引构建脚本。
- 用于验证当前 AI assistant 链路的合约、测试和 probe 脚本。
- `backend/scripts/diagnostics/` 下的诊断脚本。

## 运行入口

| 路径 | 分类 | 动作 |
| --- | --- | --- |
| `backend/app.py` | Flask 入口；注册所有 API blueprint，并在本地运行时启动 worker | 保留 |
| `backend/Dockerfile` | 通过 supervisord 启动的生产容器入口 | 保留 |
| `backend/docker-compose.yml` | 运行时服务编排 | 保留 |
| `backend/docker-compose.override.yml` | 本地开发覆盖配置，挂载源码并启用 Flask 热重载 | 保留 |
| `backend/config/supervisord.conf` | 启动 Flask/Gunicorn 和 AI article worker | 保留 |
| `backend/config.py` | 运行时配置和必需目录 | 保留 |
| `backend/runtime_env.py` | 环境变量加载与校验 | 保留 |
| `backend/requirements.txt` | Python 依赖清单 | 保留 |

## API 路由

| 路径 | 证据 | 动作 |
| --- | --- | --- |
| `backend/api/data_routes.py` | 由 `app.py` 注册；前端表格/搜索页面调用表数据端点 | 保留 |
| `backend/api/search_routes.py` | 由 `app.py` 注册；前端全局搜索调用 `/api/search` 和 `/api/fuzzy-search` | 保留 |
| `backend/api/stats_routes.py` | 由 `app.py` 注册；首页和图表调用统计端点 | 保留 |
| `backend/api/sequence_routes.py` | 由 `app.py` 注册；BLAST/sequence 工具调用序列端点 | 保留 |
| `backend/api/export_routes.py` | 由 `app.py` 注册；下载页调用导出端点 | 保留 |
| `backend/api/ai_routes.py` | 由 `app.py` 注册；前端 assistant 调用 `/api/ai/chat/stream` | 保留 |
| `backend/api/ai_article_search_routes.py` | 由 `app.py` 注册；文档抽取 UI 调用 AI article 端点 | 保留 |

## 数据库与搜索基础设施

| 路径 | 证据 | 动作 |
| --- | --- | --- |
| `backend/database.py` | 被 app、路由、脚本和 worker 使用 | 保留 |
| `backend/schema_service.py` | 被 data/search 路由和 AI schema index 使用 | 保留 |
| `backend/search_index.py` | 被 data/search 路由使用 | 保留 |
| `backend/search_text.py` | 被 search index 和 SQL 工具函数使用 | 保留 |
| `backend/table_metadata.py` | 被 data 路由用于数据版本信息 | 保留 |
| `backend/sql_utils.py` | 被 data/export/search/schema helper 和 SQL builder 使用 | 保留 |
| `backend/analytics.py` | 被 `backend/api/data_routes.py` 的 heatmap 端点使用 | 保留 |
| `backend/config/schema_registry.json` | 被 data 路由、schema index 和 AI article 映射使用 | 保留 |

## AI Assistant V2

| 路径组 | 证据 | 动作 |
| --- | --- | --- |
| `backend/services/ai_service.py` | SSE pipeline 主编排 | 保留，后续只做重构 |
| `backend/services/assistant_help.py` | 从 `ai_service.py` 拆出的产品帮助识别和 LLM 回答 helper | 保留 |
| `backend/services/assistant_clarification.py` | 从 `ai_service.py` 拆出的 pending clarification helper | 保留 |
| `backend/services/contracts/` | 后端 v2 Pydantic 合约和 schema 生成源 | 保留 |
| `backend/services/plan_*`、`tool_*`、`sql_builder.py` | tool-plan 生成、守卫、执行和 SQL 编译 | 保留 |
| `backend/services/*router*`、`trusted_slot_binder.py`、`analytic_intent.py`、`scope_resolver.py` | 能力路由和语义规划 | 保留 |
| `backend/services/response_synthesizer.py`、`answer_summarizer.py`、`result_*`、`searchable_focus.py` | 响应构建和前端辅助元数据 | 保留 |
| `backend/services/ai_indexes/` | Assistant entity/schema/value/gene indexes | 保留 |
| `backend/ai_indexes_cache/*.json` | AI indexes 消费的运行时索引缓存 | 保留 |

## AI Article Search

| 路径组 | 证据 | 动作 |
| --- | --- | --- |
| `backend/services/ai_article_search_*` | AI article search 的处理器、解析器、LLM 和数据库标准化逻辑 | 保留 |
| `backend/scripts/ai_article_search_worker.py` | 本地运行时由 app 启动，容器中由 supervisord 启动 | 保留 |
| `backend/scripts/db_sync.py` | 被 worker 和 AI article database service 使用 | 保留 |
| `backend/backend_operator/` | 数据库维护和 AI article 队列数据库 helper | 排除在本次清理之外；不要修改 |

## 脚本

| 路径 | 分类 | 证据 | 动作 |
| --- | --- | --- | --- |
| `backend/scripts/generate_ai_contract_schemas.py` | 合约生成器 | package script `contracts:check` 和测试使用 | 保留 |
| `backend/scripts/run_ai_assistant_stress_v14.py` | 当前 assistant stress runner | 清理审计文档引用；导入当前 v2 contracts/tools | 保留 |
| `backend/scripts/run_ai_assistant_index_chain_v14_1.py` | 当前 index-chain probe | 使用当前 AI index 模块 | 保留 |
| `backend/scripts/generate_ai_assistant_new_arch_stress_v14.py` | 当前 v14 case generator | 生成当前 stress cases | 保留 |
| `backend/scripts/generate_ai_assistant_index_chain_v14_1.py` | 当前 index-chain case generator | 生成当前 index-chain cases | 保留 |
| `backend/scripts/sse_client.py` | 共享 SSE probe client | 被 latency/prod probes 使用 | 保留 |
| `backend/scripts/diag_ai_latency.py` | 生产延迟诊断 | 引用当前 SSE 端点 | 保留 |
| `backend/scripts/diag_ai_latency_suite.py` | 生产延迟诊断套件 | 引用当前 SSE 端点 | 保留 |
| `backend/scripts/ai_production_probe.py` | 生产 probe | 引用 `sse_client.py` | 保留 |
| `backend/scripts/build_ai_indexes.py` | 重建运行时 AI index 缓存 | 必需的缓存生成器 | 保留 |
| `backend/scripts/build_species_alias_cache.py` | 物种别名缓存维护脚本 | 作为维护脚本保留 | 保留 |
| `backend/scripts/fill_chinese_names.py` | 人工整理物种中文名维护脚本 | 作为维护脚本保留 | 保留 |
| `backend/scripts/evaluate_semantic_frame_policy.py` | semantic policy evaluator | 被 docs/query_test 引用 | 保留 |
| `backend/scripts/calibrate_semantic_policy_weights.py` | semantic policy calibration | 被 docs/query_test 引用 | 保留 |
| `backend/scripts/generate_semantic_frame_policy_v10.py` | semantic policy case generator | 被 docs/query_test 引用 | 保留 |
| `backend/scripts/diagnostics/` | 清理过程中创建的可复用诊断脚本 | 保留 |
| `backend/scripts/investigate_doi.py` | 过时的一次性 DOI 对比脚本 | 输入 `zoteroData.csv` 和 `missing_references.txt` 不存在；无运行时引用 | 删除 |
| `backend/check_csv_counts.py` | 过时的一次性 CSV 计数脚本 | 硬编码不存在的 `*_update_1.csv` 文件；无引用 | 删除 |

## 数据与缓存资产

| 路径组 | 分类 | 动作 |
| --- | --- | --- |
| `backend/outer_reference/data/` | 维护和索引构建使用的源/参考数据 | 保留 |
| `backend/outer_reference/RAGdictionary/` | Assistant 帮助/参考上下文 | 保留 |
| `backend/ai_indexes_cache/` | AI assistant indexes 消费的运行时缓存 | 保留 |
| `backend/scripts/cols.json` | 脚本支撑数据；本轮未删除 | 保留到脚本专项审计证明其无用为止 |

## 本轮已执行的删除白名单

- `backend/check_csv_counts.py`
- `backend/scripts/investigate_doi.py`

本轮没有读取、移动、编辑或删除 `backend/backend_operator/` 下的任何文件。
