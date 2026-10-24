# AI Workbench 可运行性修复方案（2026-10-20）

目标：让"点 NEW → 加材料 → 生成报告 → 读报告/追问"在本地与远端都能跑通，并让失败时的提示能指向真实原因。
范围：AI Workbench（`/ai-workbench`）及其依赖的 V16 报告流水线；不含 Reader 模型质量、评测与全库数据补全。

## 1. 症状与证据

| # | 症状 | 实测证据 | 判定 |
|---|---|---|---|
| S1 | 本地点 "+ NEW" 弹 `Request failed with status code 500` | 停掉后端容器后，经 `127.0.0.1:8100/api` 代理 POST，代理返回 500（连不上 `127.0.0.1:5000`，返回 HTML） | 代理层转发失败，不是业务 500 |
| S2 | 后端在跑但工作台表未建 | 直连 `127.0.0.1:5000` 返回 503 `WORKBENCH_UNAVAILABLE` | 缺 `ai_workspaces` 等表 |
| S3 | 报告生成到 composer 阶段失败 | SSE `failed`：`400 Client Error … api.deepseek.com/v1/chat/completions`；补全 provider 原文后为 `Prompt must contain the word 'json' …` | 报告模式 prompt 丢失 JSON 指令 |
| S4 | 失败提示只有 URL，无法定位 | `LlmGatewayError` 约定被裸 `HTTPError` 绕过 | 网关异常契约破坏 |
| S5 | 前端把代理 500 原样展示 | `workbenchError` 只回退到 `error.message` | 文案缺少"后端不可达"语义 |

## 2. 根因

1. **环境**：Docker Desktop 未启动 → `rnai-postgres`/`rnai-backend` 未运行，前端代理 500；本地库为空库且工作台表从未初始化。
2. **代码（P0）**：`backend/services/v16/composer.py` 报告模式用 `report_instruction + OUTPUT_SCHEMA=…` **整段替换** system 消息，而请求固定带 `response_format={"type":"json_object"}`。DeepSeek 规定该模式下 prompt 必须出现 "json"，替换后消失 → 每次生成报告必然 400。
3. **代码（P1）**：`backend/services/v16/llm_gateway.py` 的 `response.raise_for_status()` 位于异常包装之外，4xx 以 `requests.HTTPError` 逃逸，调用方拿不到状态码与 provider 原文，也不进入统一的 `LlmGatewayError` 语义。
4. **代码（P2）**：`src/api/workbench.js` 未区分"有 JSON 错误体的 5xx"与"代理/网关返回 HTML 的 5xx"。

## 3. 修复项

状态：`已完成（本地）` / `待实施`。

| 编号 | 优先级 | 修复 | 位置 | 状态 |
|---|---|---|---|---|
| F1 | P0 | 环境基线：启动容器、恢复本地库、初始化工作台 schema | 见 §4 | 已完成 |
| F2 | P0 | 报告模式 prompt 保留 JSON 指令 | `backend/services/v16/composer.py:101-106` | 已完成 |
| F3 | P1 | 4xx 转为 `LlmGatewayError(V16_LLM_PROVIDER_REJECTED)` 并附 provider 原文（≤240 字符） | `backend/services/v16/llm_gateway.py:149-157` | 已完成 |
| F4 | P2 | 前端 5xx/503 文案分流 | `src/api/workbench.js:36-51` | 已完成 |
| F5 | P3 | 过期单测断言（中文提示 → 英文） | `src/composables/__tests__/useReaderTask.test.js:15` | 已完成 |
| F6 | P1 | 远端同步部署（同代码，远端仍是旧行为） | 部署流程 | 待实施 |
| F8 | P2 | paper 链路真跑一次（上传 PDF → Reader → 工作台材料 → 报告） | 联调 | 待实施 |
| F9 | P3 | 工作台 UI 冒烟（NEW / 保存 / 生成 / 追问） | 联调 | 待实施 |

### F2 关键改动

```python
# backend/services/v16/composer.py
if report_mode:
    messages[0]['content'] = ("Return JSON matching the schema. " + report_instruction
                              + f'OUTPUT_SCHEMA={json.dumps(schema, ensure_ascii=False)}')
```

非报告模式路径不变；`ENGLISH_OUTPUT_INSTRUCTION` 仍在其后拼接。

### F3 关键改动

```python
# backend/services/v16/llm_gateway.py
if status >= 400:
    detail = str(getattr(response, "text", "") or "").strip().replace("\n", " ")[:240]
    raise LlmGatewayError(purpose, "V16_LLM_PROVIDER_REJECTED",
        f"Provider rejected the request (status {status}): {detail}".strip(),
        status_code=status, attempts=attempt)
```

`429/5xx` 的重试分支保持在前，语义不变。

### F4 关键改动

- 非 JSON 体的 5xx → `The workbench service is unreachable. Check that the backend is running, then try again.`
- 503 且有 `{error}` → 透出服务端原文（如 `Workbench storage unavailable`）
- 503 且无错误体 → `The workbench storage is unavailable. Initialize the workbench schema and try again.`
- 409 / 404 / `MATERIALS_NOT_READY` / `MATERIAL_CHANGED` 保持既有文案

## 4. 环境基线（可重复执行）

```powershell
# 1) 启动 Docker Desktop 后确认容器
docker ps --format "{{.Names}}\t{{.Status}}"          # rnai-postgres healthy, rnai-backend Up

# 2) 本地库为空时恢复 2026-06-13 快照（原空目录先备份）
cd backend
Move-Item postgres_data postgres_data.empty.<ts>
New-Item -ItemType Directory postgres_data
python -c "import zipfile;zipfile.ZipFile('postgres_data_2.zip').extractall('postgres_data')"
Remove-Item postgres_data\postmaster.pid -ErrorAction SilentlyContinue
docker compose up -d postgres

# 3) 初始化/收敛工作台 schema（幂等，含旧表补 revision）
python scripts/maintenance/init_ai_workbench_schema.py
```

恢复后现状：业务表 9 张（`sigs` 1648 行、`others` 4974 行），应用启动时自建 reader 与 fact_graph 表，合计 25 张；`/api/stats/*` 与五张数据表的读接口实测均 200。

## 5. 验收

| 层 | 命令 | 期望 |
|---|---|---|
| 后端定向 | `python scripts/testing/test_router.py --group-id workbench_core --group-id workbench_v16 --group-id workbench_stream --group-id workbench_match_network --group-id v16_llm_gateway` | 327 passed, exit 0 |
| 数据库组 | `python scripts/testing/test_router.py --group-id workbench_postgres` | 12 passed, exit 0（含旧表 `revision` 自动补齐用例） |
| 前端 | `npx vitest run` | 119 passed, exit 0 |
| 接口 | 经 8100 代理 `POST /api/ai/workspaces` | 201，`revision=1` |
| 端到端 | 文本材料 → 建报告 → SSE → 读报告 → 追问 | `complete` ×2，报告 `completed` |

本次已按上表全部执行通过（327 / 12 / 119）。

## 6. 部署与回滚

**远端（F6）**：远端容器是挂载 `/www/backend/RNAi` 运行（与本地 compose 一致），同步 `composer.py`、`llm_gateway.py` 后重启 `rnai-backend` 容器即可；若远端镜像内置代码而非挂载，则需重建镜像。前端 `workbench.js` 随前端构建发布。

**本地回滚**：

- 代码：`git checkout -- backend/services/v16/composer.py backend/services/v16/llm_gateway.py`；`src/api/workbench.js`、`tests/…`、`backend/backend_operator/ai_workbench_repository.py` 在本次修改前即为未提交文件，需手工还原改动段落。
- 数据：把 `postgres_data` 换回 `postgres_data.empty.20261020-175536`，或重新解压 `postgres_data_2.zip`。
- 容器：`cd backend && docker compose down`。

## 7. 风险与取舍

| 风险 | 说明 | 处置 |
|---|---|---|
| provider 原文外泄 | 4xx 响应体回显给前端 | 仅截取 240 字符；DeepSeek 错误体只含 message/request_id，不含 prompt；已有单测断言不出现密钥与 prompt |
| 旧表补列影响 | `ALTER TABLE … ADD COLUMN IF NOT EXISTS revision` 对已有表加 `NOT NULL DEFAULT 1` | 仅在列缺失时执行；真实 PG 用例已覆盖；不触碰其他列（`NOT NULL` 校验可能因历史空值失败） |
| 报告 prompt 变化 | 多一句 JSON 指令 | 只影响报告模式；装配与校验逻辑不动；已有 `workbench_report` 契约测试兜底 |
| 5xx 文案分流 | 若真实业务 500 返回 HTML，会被判为"不可达" | 后端统一 JSON 错误体，实际不冲突；保留 `payload.code` 分支优先 |

## 8. 明确不做

- 不给前端加自动重试去掩盖 500（会把环境故障变成静默失败）。
- 不用 `CREATE TABLE IF NOT EXISTS` 修 schema 漂移（上次线上 422 的成因）。
- 不把 provider 4xx 归入可重试错误。
- 不重跑 Reader 全量评测、不改 V16 模型与预算。

## 9. 后续顺序建议

1. F6 远端部署 + 一次远端报告生成（验证 composer 修复在生产同样生效）。
2. F8 paper 链路真跑（唯一未验证的主流程）。
3. F9 UI 冒烟，作为每次改动的固定回归项。

## 10. 撤销的判断

初版方案曾列 F7「本地库缺 `genes`/`pests` 导致 `/api/stats/*` 503」，复核后撤销，理由：

- 这两个名字是**列语义**（`"Target Gene"`、`"Target Pest"`），不是表；`stats_routes.py` 只查 `VALID_TABLES` 的五张表（`sigs/higs/migs/vigs/others`）。
- 本地五张表齐全，`/api/stats/home|pests|genes|radial-tree|sankey` 实测全部 200，返回 `Target Pest 263 / Pest Order 16 / Target Gene 4820 / Entry 7477 / Reference 2357`，与远端 2026-06-13 快照一致。
- 后端与前端均无 `FROM genes` / `FROM pests` 引用。

早前看到的 503 来自恢复前的空库（`relation "sigs" does not exist`），与 `genes`/`pests` 无关。教训：环境类结论要以接口实测为准，不要由表清单反推。
