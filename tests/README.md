# Tests

后端测试通过组 ID 路由。注册表为 [test_groups.json](test_groups.json)，执行入口为 [test_router.py](../scripts/testing/test_router.py)。统一使用 pytest，兼容 unittest 类及 pytest 参数化测试；`unittest discover` 不能覆盖全部测试。

## 按 ID 执行

```text
python scripts/testing/test_router.py --list
python scripts/testing/test_router.py --group-id data_association_core
python scripts/testing/test_router.py --group-id data_association_core --group-id data_association_postgres
python scripts/testing/test_router.py --group-id reader_core --dry-run --json
```

多个 ID 取文件并集，在一个 pytest 进程中运行，同一个文件只执行一次。默认使用 `-q`；不指定 ID 会报错，不回退为全量。CLI 可从任意目录使用绝对脚本路径调用，测试执行目录固定为仓库根目录。

| ID | 测试范围 | 使用时机 |
| --- | --- | --- |
| `smoke` | 环境加载、Reader 字段校验、AI Assistant runtime gate | 最小启动/契约检查，不代表所有模块完整验收 |
| `api_guards` | 客户端身份解析、限流容器上限、facet 列白名单与 SQL 生成 | 修改 API 入口限流、缓存或筛选项接口 |
| `runtime_common` | 环境加载、DeepSeek HTTP 客户端 mock | 修改公共环境或 HTTP 网关 |
| `reader_core` | Reader 抽取、PDF、提示词、契约、呈现、worker、路由与 SSE | Reader 模块改动 |
| `ai_assistant_core` | AI Assistant 查询、编译、证据、judge/composer 及图证据 | AI Assistant 助手改动 |
| `ai_assistant_graph` | AI Assistant 图证据适配 | 只修改图查询适配时 |
| `fact_graph_core` | CPR、事实图编译、schema、离线 repository | 主线 A 的纯逻辑改动 |
| `fact_graph_postgres` | PostgreSQL 发布、快照、回滚 | 修改 A 数据库语义时 |
| `data_association_core` | 固定图路径、provider 和证据查询 | 数据关联分析改动 |
| `data_association_postgres` | 数据关联分析 PostgreSQL 和已发布图集成 | 修改真实 provider 时 |
| `benchmark` | 固定 benchmark、指标、评估和报告工具的测试 | 修改评估工具时；不自动发起真实 LLM benchmark |
| `maintenance` | 索引、导出、direct SQL baseline 工具 | 修改维护/基线工具时 |
| `test_router` | 路由器自身的边界和执行测试 | 修改路由工具/注册表时 |
| `backend_all` | 后端全部离线测试，排除两份 PostgreSQL 测试文件 | 跨模块合并或阶段验收；不包含 tooling 测试 |

`*_postgres` 组按注册配置开启对应的 `RUN_*_POSTGRES_TESTS=1`，需要已配置的测试数据库连接。路由器先把这两个开关设为 `0`，再应用所选组配置，避免继承终端遗留开关；不会修改父进程环境。`PYTEST_ADDOPTS` 不传给子进程，其他环境（含数据库连接配置）保留。连接凭据不放进注册表或报告。

## 部署流程提交

部署任务可直接提交一个/多个 `--group-id`，也可提交 JSON 文件：

```json
{"group_ids": ["data_association_core"]}
```

仓库提供 [requests/research_b.json](requests/research_b.json) 示例：

```text
python scripts/testing/test_router.py --request tests/requests/research_b.json --dry-run --json
python scripts/testing/test_router.py --request tests/requests/research_b.json --report test-results/research-b.json --timeout 120
```

需要验证数据关联分析的数据库变更时，显式再传 `--group-id data_association_postgres`。请求文件只接受 `group_ids`；不支持提交命令、任意路径或环境变量。

部署程序应等待命令结束，并检查退出码。若消费报告，必须同时检查 `status == "passed"` 与 `exit_code == 0`；`planned` / `listed` / `validated` / `collected` 只表示检查、计划或收集完成，`passed_subset` 表示仅运行了筛选或上次失败的用例。部署验收不传 `-k`、`--lf` 或 `--collect-only`。工具提供测试门禁，部署操作本身由现有部署系统负责。

报告包含组 ID、去重后的测试文件、配置的数据库开关、命令参数、耗时和退出码。pytest 输出实时转发到终端/部署日志。报告在执行结束后原子替换；未知 ID 等可处理错误会写入失败报告，防止沿用旧的成功结果。启动时的参数解析错误应以进程非零退出码为准。

| 退出码 | 含义 |
| --- | --- |
| `0` | pytest 成功，或 list/check/dry-run 成功（看报告 status 区分） |
| `1` | pytest 测试失败 |
| `2` | 路由配置/参数错误，或 pytest 中断 |
| `3` / `4` / `5` | 原样保留 pytest 内部错误/用法错误/未收集到测试的退出码 |
| `124` | 达到 `--timeout`，当前 pytest 子进程被终止 |
| `130` | 用户中断路由器 |

路由器不提供后台队列、远程执行或自动部署。timeout 管理直接 pytest 子进程；若未来测试自行创建长期运行的服务，需由该测试负责清理。

## 新增模块注册

1. 在 `tests/backend/` 添加实际行为测试。
2. 在注册表添加稳定、可读的 ID；已有 ID 保持兼容，不随文件改名。
3. 配置测试文件或 glob、说明；仅当需要数据库集成时配置两个允许的 PostgreSQL 开关之一。
4. 执行注册审计、dry-run，再执行该 ID。注册审计不运行测试。

```json
"new_module_core": {
  "description": "新模块的核心行为和接口",
  "paths": ["tests/backend/test_new_module_*.py"]
}
```

```text
python scripts/testing/test_router.py --check-registry
python scripts/testing/test_router.py --group-id new_module_core --dry-run
python scripts/testing/test_router.py --group-id new_module_core --pytest-arg=-x
```

审计会拒绝不存在/空匹配的路径，并检查每个后端测试文件是否分配了专项 ID；`backend_all` 和 `smoke` 不算模块归属，因此新增测试不会被全量组掩盖。重叠分组允许，如 CPR 同时影响 Reader 和图编译。

文件模式支持目录、单个 `test_*.py` 与 glob，仅限仓库 `tests/` 下，拒绝外部路径。注册表和请求 JSON 拒绝重复键和未知字段。

## 高效验证约定

局部修复先运行相应用例或模块 ID；模块完成时跑该 ID 一次。修改跨模块契约时组合受影响的 ID；仅数据库语义变更添加数据库组。通过后没有新变更或新失败就不重复全量。

```text
python scripts/testing/test_router.py --group-id data_association_core --pytest-arg=-x
python scripts/testing/test_router.py --group-id data_association_core --pytest-arg=-k --pytest-arg=dedup
python scripts/testing/test_router.py --group-id data_association_core --pytest-arg=--durations=5
```

`--pytest-arg` 只接受输出/筛选选项：`-q`、`-v`、`-vv`、`-x`、`-k` 及其表达式、`--collect-only`、`--lf`、`--ff`、`--disable-warnings`、`--durations=N`、`--maxfail=N`、`--tb=...`。不允许通过此参数追加测试路径、切换配置或加载插件。`--lf` 只适合本地修复循环，部署验收应运行所选完整组。

`data/` 保存 Reader 评测 PDF 与别名缓存（`data/fixtures/`、`data/reference_caches/`）；`tests/fixtures/` 保存测试样例。两者都不是待执行的测试组。
