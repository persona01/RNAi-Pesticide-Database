# 生产部署指南（2026-10-20）

适用于当前代码（含 AI Workbench 报告意图持久化、Reader 阅读进度、报告 prompt/网关修复）。
架构：浏览器 → nginx（可选 frp 隧道）→ `dist/spa` 静态资源 + `/api` 反代 → `127.0.0.1:5000`（容器 `rnai-backend`，gunicorn + supervisor 管理 Reader worker）→ `rnai-postgres:5432`。

---

## 1. 构建产物

已在 `D:\Profession\RNAi_Database\project\quasar-main` 执行：

```bash
pnpm run build        # 等价 quasar build
```

| 项目 | 值 |
|---|---|
| 模式 | SPA，Vue Router **hash** 模式（`/#/...`） |
| 输出目录 | `dist/spa` |
| 体积 | 总体约 17.9 MB；JS 62 个约 2.62 MB，CSS 约 0.31 MB，`pdf.worker.min.mjs` 1.2 MB |
| 入口 | `dist/spa/index.html`（引用 `/assets/index-*.js`、`index-*.css`） |
| 校验 | `dist/spa/assets/AnalysisWorkbenchPage-*.js` 中可搜到 `This run continues if you switch pages`，说明本次改动已进包 |

因为使用 hash 路由，nginx **不需要**做 history 回退，静态目录根路径直接可用。

---

## 2. 目录约定（沿用远端 `/www/backend/RNAi`）

```
/www/RNAi/frontend/current/      # dist/spa 内容（软链切换到上一版）
/www/RNAi/frontend/releases/20261020-1858/
/www/backend/RNAi/               # 代码 + docker-compose.yml + .env
/www/backend/RNAi/uploads/       # PDF 与生成文件（必须持久化）
/www/backend/RNAi/postgres_data/ # PG 数据目录
```

---

## 3. 发布前端

```bash
# 本机
scp -r dist/spa/* user@host:/www/RNAi/frontend/releases/20261020-1858/

# 服务器：原子切换
cd /www/RNAi/frontend
ln -sfn releases/20261020-1858 current
nginx -t && systemctl reload nginx
```

首次部署先 `mkdir -p releases`，`current` 指向新目录。回滚就是 `ln -sfn releases/<上一版> current`。

---

## 4. nginx 关键配置

在 `http {}` 块（nginx.conf 顶层，不在 `server` 内）先声明限流区。进程内的限流只做公平排队，真正的滥用边界在这里：

```nginx
limit_req_zone $binary_remote_addr zone=api_burst:10m rate=20r/s;
limit_req_zone $binary_remote_addr zone=api_ai:10m    rate=1r/s;
```

```nginx
server {
    listen 443 ssl http2;
    server_name <你的域名>;

    ssl_certificate     /etc/letsencrypt/live/<域名>/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/<域名>/privkey.pem;

    root /www/RNAi/frontend/current;
    index index.html;

    # 上传 PDF 最大 100 MB（后端默认上限 AI_ARTICLE_SEARCH_MAX_UPLOAD_MB=100）
    # 留出 multipart 余量，否则 100 MB 的 PDF 会先被 nginx 413
    client_max_body_size 110m;

    # 带 hash 的静态资源长缓存；入口文件禁止缓存
    # 完整片段见 deploy/nginx/static-cache.conf
    # 只写 add_header，不再叠加 expires，否则响应里会有两条 Cache-Control。
    location /assets/ {
        add_header Cache-Control "public, max-age=31536000, immutable";
        access_log off;
    }
    location = /index.html {
        add_header Cache-Control "no-store";
    }

    # AI 流式接口：长连接、单 IP 限速
    location = /api/ai/chat/stream {
        limit_req zone=api_ai burst=4 nodelay;
        limit_req_status 429;

        proxy_pass http://127.0.0.1:5000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # 流式响应必须关闭缓冲
        proxy_buffering off;
        proxy_cache off;
        gzip off;

        proxy_read_timeout 900s;
        proxy_send_timeout 900s;
    }

    # 后端：路径原样转发，不要加结尾斜杠或 rewrite
    location /api/ {
        limit_req zone=api_burst burst=20 nodelay;
        limit_req_status 429;

        proxy_pass http://127.0.0.1:5000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # AI 流式响应：关闭缓冲，否则前端收不到增量事件
        proxy_buffering off;
        proxy_cache off;
        gzip off;

        # 报告/长回答可能跑 3–5 分钟
        proxy_read_timeout 900s;
        proxy_send_timeout 900s;
    }
}
```

注意：
- SSE 接口为 `POST /api/ai/chat/stream`，后端响应头已带 `X-Accel-Buffering: no`，但 nginx 侧仍建议显式 `proxy_buffering off`；
- 不要把 `/api` 代理到 `8100`（那是开发服务器）；生产没有 Vite 代理；
- 后端用 `X-Forwarded-For` 的**最后一跳**作为客户端地址（默认 `TRUSTED_PROXY_HOPS=1`），客户端伪造的头部不会改变限流身份。若前置还有 frp/CDN，把它设为实际层数。

### 4.1 静态缓存必须实测，不能只看配置

2026-10-26 线上实测：`/assets/index-*.js` 返回 `Cache-Control: max-age=60`，`index.html` 没有缓存头，
每张静态响应还带 `Set-Cookie: server_name_session=...`。也就是说上面的配置在线上没有生效，
或者被入口机（frp / 反向代理 / 面板模板）覆盖了。首屏约 630 KB，gzip 后约 300 KB，在
50–80 KB/s 的线路上意味着每次回访都要重下。

发布后跑：

```bash
python scripts/ops/check_static_cache.py --base https://<域名>
```

它检查四件事：`/assets/*` 是否 immutable、是否能用 `If-None-Match` 换到 304、`index.html` 是否
不缓存、`/api/stats/homepage` 是否带 ETag 并能 304。三项失败就说明头没有落到实际响应上，
要逐层确认是源站还是入口机加的（两边都可能是响应头的最终来源）。

### 4.2 首页聚合接口

首页原本打三次（`/api/stats/home`、`/pests`、`/genes`），现在合并为一次：

```bash
curl -s https://<域名>/api/stats/homepage          # {home, pests, genes}
```

三个聚合共用一条数据库连接，结果带 `ETag` 和 `Cache-Control: public, max-age=60`，重复访问返回 304。
旧接口保留，前端只在新版本里切到合并接口。每个 worker 的第一次请求会在后台预热这份缓存
（`STATS_WARMUP=0` 可关闭），避免发布后第一波访问同时冷启动。

---

## 5. HTTPS / frp 隧道

如果对外是 frp 转发：

1. **证书域名必须与访问域名一致**。frps 的 `vhostHTTPSPort` 用证书时，证书 CN/SAN 不含实际域名 → 浏览器报证书错误或"不安全"。
2. 更新证书后要**重启 frps**（证书、`frps.toml` 只在启动时读取）。
3. HTTP 入口重定向到 HTTPS，避免前端页面 HTTPS 而接口被降级成 HTTP（浏览器会拦混合内容）。
4. 后端只应监听本机：`5000` 不要暴露公网，用防火墙只放行 443（以及 ssh）。
5. 隧道链路上保留 `X-Forwarded-Proto`，否则后端拼出的外部链接会是 `http://`。

---

## 6. 后端与数据库

```bash
cd /www/backend/RNAi
docker compose -f docker-compose.yml up -d --build
```

生产只使用 `docker-compose.yml`。开发热载是独立的 `docker-compose.dev.yml`，**不会被自动加载**（Compose 只自动合并 `docker-compose.override.yml` 这个名字，本项目已不再使用该文件名），必须显式 `-f` 叠加：

```bash
# 仅本机开发
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d
```

生产模式检查：
- `FLASK_ENV=production`、`APP_ENV=production`、`REQUIRE_RUNTIME_SECRETS=true`；
- 应用配置**全部固定写在 compose 的 `environment:`**，容器不再用 `env_file` 整体注入`.env`；`docker inspect rnai-backend --format '{{json .Config.Env}}'` 就是唯一真相；
- `.env` 只承担两件事：compose 插值（`POSTGRES_DB/USER/PASSWORD`、`CORS_ALLOWED_ORIGINS`）和密钥（`DEEPSEEK_API_KEY`、`DEEPSEEK_API_BASE/MODEL`）。改 `.env` 不会改变已固定的生产行为开关；
- 后端端口只绑本机 `127.0.0.1:5000:5000`，PG 限制 `127.0.0.1:5432:5432`；两者都必须经 nginx/firewall，不能直连；
- gunicorn 为 `4 worker × 4 gthread 线程`（并发 16），`POSTGRES_POOL_MAX_SIZE=12`（单次搜索请求可能同时占用 2 条连接，池不能小于线程数）。

**进程管理（supervisor）**

```bash
docker exec rnai-backend supervisorctl status
docker exec rnai-backend supervisorctl restart gunicorn                       # 只重启 Web，不动 Reader worker
docker exec rnai-backend supervisorctl restart AI-article-search-worker:*
```

**运行时准备（容器启动自动执行，幂等）**

`APP_ENV=production` 时，容器的 `docker-entrypoint.sh` 会先执行：

```bash
python -m scripts.init_runtime
# 输出：AI workbench schema ready / search index ready (251877 rows) / warmed <table> facets
```

它做三件事：补建 `ai_workspaces` 等表（含早期表的 `revision` 列）、确保 `search_index` 存在且非空（空则重建）、预热各表 facet 查询。**搜索索引只在启动时准备，请求路径不会再建表或重建**；索引不可用时接口返回 `503 INDEX_NOT_READY` 而不是挂 15 秒。

需要手工重跑或强制重建时（容器内执行）：

```bash
docker compose exec rnai-backend python -m scripts.init_runtime            # 幂等检查
docker compose exec rnai-backend python -m scripts.init_runtime --rebuild  # 强制重建索引
```

**空库恢复（仅当确认为空库或误删）**

```bash
cd /www/backend/RNAi
docker compose stop postgres
mv postgres_data postgres_data.empty.$(date +%Y%m%d-%H%M%S)
mkdir postgres_data
python -c "import zipfile;zipfile.ZipFile('postgres_data_2.zip').extractall('postgres_data')"
rm -f postgres_data/postmaster.pid
docker compose up -d postgres
docker compose -f docker-compose.yml up -d rnai-backend   # 启动时自动补 schema 与索引
```

`postgres_data_2.zip` 只用于恢复，**不要放在 `backend/` 构建目录里**（已在 `.dockerignore` 排除，但移出构建上下文更稳）。

基线：业务表 9 张（`sigs` 1648、`others` 4974），加 Reader/fact_graph 共 25 张，`search_index` 约 25 万行。

---

## 7. 部署后冒烟（5 分钟）

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://<域名>/                    # 200，返回 index.html
curl -s -o /dev/null -w '%{http_code}\n' https://<域名>/api/stats/home      # 200
curl -s -X POST https://<域名>/api/ai/workspaces \
  -H 'Content-Type: application/json' \
  -H 'X-AI-Article-Search-Session: smoke-1' \
  -d '{"title":"smoke"}'                                                     # 201，revision=1

# 运行时形态：必须是 supervisord + gunicorn gthread，不能是 python app.py
docker inspect rnai-backend --format '{{.Config.Cmd}}'
docker exec rnai-backend supervisorctl status
ss -lntp | grep -E ':5000|:5432'                                             # 都应只监听 127.0.0.1
```

UI 冒烟顺序：打开 `/#/ai-workbench` → NEW → ADD MATERIAL 上传一篇 PDF → 等待提取完成 → 报告入队并在后台运行（此时切页、刷新都不影响）→ ANALYSIS REPORT 出内容 → ASSOCIATION ANALYSIS 出网络图。

报告不再走 `POST /api/ai/chat/stream`，改为"排队 + 轮询"：

```bash
# 入队（202，立刻返回）
curl -s -X POST https://<域名>/api/ai/workspaces/<ws>/reports/<rid>/run \
  -H 'X-AI-Article-Search-Session: smoke-1'
# 轮询（status/stage/stage_detail/heartbeat_at）
curl -s https://<域名>/api/ai/workspaces/<ws>/reports/<rid> \
  -H 'X-AI-Article-Search-Session: smoke-1'
# 取消
curl -s -X POST https://<域名>/api/ai/workspaces/<ws>/reports/<rid>/cancel \
  -H 'X-AI-Article-Search-Session: smoke-1'
```

作业进程与日志：

```bash
docker exec rnai-backend supervisorctl status                 # report-worker_00/01 + report-sweeper 应为 RUNNING
docker exec rnai-backend tail -n 100 /var/log/supervisor/report_worker.err.log
docker exec rnai-backend tail -n 100 /var/log/supervisor/report_sweeper.err.log
```

`ai_analysis_reports` 新增列：`run_requested_at`（排队时间）、`cancel_requested`、`stage`、`stage_detail`、`heartbeat_at`（worker 每 10 秒刷新）、`worker_id`。心跳超过 90 秒未更新会被自动置为 `interrupted`；deadline 从**领取时刻**起算 600 秒，排队不消耗它。

**报告执行进程（2026-10-27）**

- `report-worker` 改为 `numprocs=2`，并补了 `process_name=%(program_name)s_%(process_num)02d`——supervisor 在 `numprocs > 1` 时要求这一行，缺了它会判整段配置无效、worker 直接不起。
- 新增 `report-sweeper` 进程（单实例）。它不放在 worker 里：worker 挂掉正是需要清扫的场景。每 30 秒做两件事：
  1. `running` 且执行它的 worker 心跳已消失（120 秒）→ `interrupted`（`worker_lost`）；
  2. **没有任何 worker 心跳**时，排队超过 5 分钟的 `pending` → `failed`（`no_worker`，附 `waited_seconds`）。有 worker 活着时不会动排队，避免“排在长任务后面”被误杀。
- 新增表 `ai_report_worker_heartbeat(worker_id, seen_at)`，每个 worker 每 10 秒写一次；`GET /api/ai/status` 返回 `{workers_alive, queued, running, oldest_queue_seconds}`，前端在“有排队且无 worker”时直接提示，而不是一直显示排队。
- 建表用 advisory lock 串行（`workers/schema_bootstrap.py`），两个 worker 同时启动时只有一个建表，另一个跳过。

**扩容/改配置后必须用 `reread + update`**，`restart` 不会把 1 个进程变成 2 个：

```bash
docker exec rnai-backend supervisorctl reread
docker exec rnai-backend supervisorctl update
docker exec rnai-backend supervisorctl status
```

回滚：把 `numprocs` 改回 1 并 `reread+update`；停掉 `report-sweeper` 只影响自动清理，不影响执行。已经判成 `failed/no_worker` 的报告是终态，代码回滚不会还原，用户需要重新生成。


**Reader 多进程（2026-10-26）**

`AI-article-search-worker` 默认 `numprocs=2`，可继续调高。原先的排他 advisory lock 已移除，改成按任务的租约：

- 领取时写 `heartbeat_at`，抽取期间每 15 秒续期；
- `recover_stale_submissions(90)` 只把心跳超过 90 秒的 `processing/retrying` 行置为失败，所以新 worker 启动不会误杀正在跑的任务；
- 启动时和每 60 秒各扫一次；
- 建表移到 `init_runtime`（`Reader tables ready`），避免多进程同时 `CREATE TABLE IF NOT EXISTS` 的竞争。

调高 `numprocs` 时要一起算模型预算：每个 worker 最多同时跑 2 个窗口（`AI_READER_WINDOW_CONCURRENCY`，代码上限 2）。

**容量基线（2026-10-26 本机实测）**

测试形态：容器内 gunicorn `4 worker × 4 gthread`，真实 PostgreSQL（7477 行），100 个模拟用户发混合只读请求（统计 / 列表 / 筛选 / 搜索），不含 AI 调用。

| 场景 | 吞吐 | p50 | p95 | p99 | 搜索 p95 | 失败 | PG 连接峰值 |
|---|---|---|---|---|---|---|---|
| 100 用户，20–30 s 思考 | 15.3 rps | 12 ms | 371 ms | 443 ms | 445 ms | 0 | 38 |
| 100 用户，5–10 s 思考（约 2.5 倍负载） | 51.3 rps | 7 ms | 227 ms | 428 ms | 420 ms | 0 | 37 |
| 同上，改成 8×8 线程 | 38.8 rps | 5 ms | 1223 ms | 30 s | 15.8 s | 45 | 打满 100 |

结论：

- **4×4 已经满足 100 并发的目标**（浏览 p95 < 800 ms、搜索 p95 < 1.5 s），这一档不需要 PgBouncer。
- **8×8 会直接打满 `max_connections=100`**，日志出现 `FATAL: sorry, too many clients already`，表现为部分请求 500 和 30 秒超时。往上加线程或 worker 之前必须满足 `worker 数 × POSTGRES_POOL_MAX_SIZE + 常驻连接 < max_connections`，或者上 PgBouncer（psycopg3 要设 `prepare_threshold=None`，`statement_timeout` 要改成事务内 `SET LOCAL`，不能再走启动参数）。
- 单篇论文抽取实测 29–106 秒；Reader 默认 2 进程，10 篇并发约 5 分钟。

**搜索路径优化（2026-10-27）**

`/api/search` 原来的成本是“15 次数据库往返”：5 次查列名（每次一个 `information_schema` 查询）+ 5 次计数 + 5 次建议词。改了两处：

- 查列名改成一条 SQL 取全部表（`schema_service._all_table_columns`），5 次 → 1 次（12.3 ms → 1.5 ms）；
- 计数按“字段集合相同”分组批量查（`search_routes.global_search`），5 次 → 1 次（11 ms 单项合计 → 7 ms）；**建议词仍逐表查**，因为合并 LIMIT 会改变返回内容。

同条件 A/B（各重启后第一次测试）：

| 指标 | 改前 | 改后 |
|---|---|---|
| 单发 p50 | 81–91 ms | 35–44 ms |
| 20 并发 p50 / p95 | ~400 / ~570 ms | ~225 / ~340 ms |
| 100 用户压测（热）p95 / 搜索 p95 | 371 / 445 ms | 230 / 317 ms |

行为未变：6 组查询（正常词、物种名、空结果、错拼、中文、限定列）的返回 JSON 与改前逐字节一致。

注意：**部署或重启后的第一批请求会明显偏慢**（实测首轮 p95 可达 1.3 s），原因是每个 worker 的数据库连接池和模糊匹配缓存都是空的；预热一轮后回落到上表。这不是搜索路径独有的问题，任何冷启动都一样。

---

## 8. 历史故障速查

| 现象 | 根因 | 处置 |
|---|---|---|
| 前端提示 `Request failed with status code 500` | 开发环境是 Vite 代理连不上 5000；生产对应 nginx **502** | 看 `docker ps`、`nginx -t`、`nginx error.log` |
| `503 WORKBENCH_UNAVAILABLE` | 没有 `ai_workspaces` 等表 | `docker compose exec rnai-backend python -m scripts.init_runtime` |
| `503 INDEX_NOT_READY` | 搜索索引不存在或为空，启动准备失败 | 看 `docker logs rnai-backend` 的 `[init_runtime]`；必要时 `--rebuild` |
| 搜索首次请求很慢或 500（旧版） | 旧版在请求里重建索引，撞 15s statement timeout | 本次构建已改为启动时准备 + 快速失败 |
| 筛选项加载慢、日志出现 `facets_columns_filtered` | 请求了不可筛选的长文本列，已按白名单忽略 | 正常行为；前端只请求可筛选列 |
| 单 IP 打 API 收到 429 | nginx `limit_req`（20 r/s，AI 流 1 r/s） | 确认不是代理层数变化；必要时调 `TRUSTED_PROXY_HOPS` |
| 保存工作台报 422/409 | 旧表缺 `revision` 列，或页面 revision 落后 | 跑启动准备补列；刷新后重试（不要手工改库） |
| 保存工作台或建报告报 422 `INVALID_INPUT`，字段指向 `materials[*].kind` | 工作区里存着已下线的 `sequence` 材料 | 先干跑 `python scripts/maintenance/purge_workbench_sequence_materials.py` 看数量，再用 `--apply` 清理；报告快照默认不动 |
| 报告每次失败，日志里有 `Prompt must contain the word 'json'` | 旧版 composer 覆盖了 JSON 指令 | 部署本次构建（`composer.py` 已修复） |
| 报告失败只报 URL、没有原因 | 旧版 gateway 让 `HTTPError` 直穿 | 本次构建已把 4xx 包装为 `V16_LLM_PROVIDER_REJECTED` 并带 provider 原文 |
| 上传 PDF 返回 413 | nginx `client_max_body_size` 或后端 `AI_ARTICLE_SEARCH_MAX_UPLOAD_MB` 偏小 | 两处都调到 ≥100m |
| AI 回答/报告"憋着不出字"或一次性吐出 | nginx 缓冲 / gzip | `proxy_buffering off; gzip off;` |
| 部署后页面空白或还是旧界面 | `index.html` 被缓存，或 assets 未更新 | 强刷；确认 `current` 指向新 release、`index.html` 引用新 hash |
| 刷新/切页面导致报告中断（旧版） | 组件卸载时 cancel 了流 | 本次构建：意图持久化 + 流在模块层，切页面不再中断 |
| 浏览器证书错误 / 不安全 | frp 证书域名不匹配或未重启 frps | 换正确域名证书，重启 frps |
| 全站报 `relation "sigs" does not exist` | 库是空集群（恢复前） | 按第 6 节恢复快照 |

---

## 9. 回滚

| 层 | 操作 |
|---|---|
| 前端 | `ln -sfn releases/<上一版> current && systemctl reload nginx` |
| 后端代码（生产 compose 不带源码挂载） | 代码在镜像里：还原文件后 `docker compose up -d --build`；**只 `restart` 会继续跑旧代码** |
| 后端代码（显式叠加 `docker-compose.dev.yml` 的挂载方式） | 还原文件后 `docker restart rnai-backend` |
| 后端镜像 | 保留上一版镜像 tag，`docker compose up -d` 指定旧 tag |
| 报告 worker / sweeper | 改 `supervisord.conf` 后 `supervisorctl reread && update`；停 `report-sweeper` 不影响执行 |
| 数据 | 停容器，`postgres_data` 换回 `.empty.*` 备份或重新解压快照 |

---

## 10. 本次构建包含的变更

- AI Workbench：报告生成意图持久化（localStorage）+ 模块级报告流（切页面不中断）、自动恢复已完成的报告、生成中提示"可离开页面"；
- 材料上传对话框去掉 Text 输入框（避免误解为阅读约束）；
- Reader 阅读进度卡片（阶段/百分比/计时/停止）；
- 报告模式 prompt 修复（保留 JSON 指令）、provider 4xx 原文透出、`revision` 列自动补齐。

---

## 11. 稳定性变更（2026-10-20 第二批）

| 变更 | 影响 | 回滚方式 |
|---|---|---|
| gunicorn `-k gthread --threads 4`，`--timeout 120`，`--max-requests 800` | AI 长连接不再占满 worker；并发从 4 提到 16 | 改回 supervisord 的 `command` 并 `docker restart` |
| `POSTGRES_POOL_MAX_SIZE=12` | 与线程数匹配（每请求最多 2 条连接） | 改回 8 |
| 容器入口执行 `python -m scripts.init_runtime` | 索引/表在启动时准备好，请求路径不再做 DDL | 删除 Dockerfile 的 `ENTRYPOINT` |
| 搜索索引不可用返回 `503 INDEX_NOT_READY` | 避免请求内重建导致的 15s 超时 | 同上 |
| facet 只接受可筛选列，单语句聚合，结果上限 1000 | 大列请求不再 500；筛选项与 schema 一致 | 回退 `api/data_routes.py` 与 `services/facet_query.py` |
| 前端删除静态 facet CSV 分支 | 开发/生产走同一条 `/facets` 路径 | 回退 `BaseSearchPage.vue` 与构建产物 |
| 客户端地址取 `X-Forwarded-For` 最后一跳 | 伪造头部不再能绕过限流 | 设 `TRUSTED_PROXY_HOPS` 或回退 `client_identity.py` |
| 限流/会话/统计缓存加上限 | 长时间运行不再无界增长 | 回退 `services/bounded_cache.py` 的引用 |

---

## 12. 部署形态收紧（2026-10-20 第三批）

| 变更 | 影响 | 回滚方式 |
|---|---|---|
| `docker-compose.override.yml` 改名为 `docker-compose.dev.yml` | 生产 `docker compose up` 不会再自动变成开发服务器；开发需显式 `-f docker-compose.yml -f docker-compose.dev.yml` | 改回文件名（不推荐） |
| 后端端口 `127.0.0.1:5000:5000` | 5000 不再公网可达，无法绕过 nginx 的 TLS 与限流 | 改回 `5000:5000`（会重新暴露调试器/接口） |
| 后端去掉 `env_file`，配置全部显式写在 compose `environment:` | 本地 `.env` 改动不再影响线上行为；`docker inspect` 即真相 | 恢复 `env_file`（行为漂移会回来） |
| postgres 只注入 `POSTGRES_*` | 数据库容器不再携带 API key | — |
| supervisord 增加 `[unix_http_server]` | `supervisorctl status/restart` 可用，可单独重启 gunicorn 或 Reader worker | 删除该段（运维能力随之失效） |
| `report-worker` `numprocs=2` + `process_name` | 两份报告可并行；缺 `process_name` 时 supervisor 会拒绝整段配置 | 改回 `numprocs=1` 并 `supervisorctl reread && update` |
| 新增 `report-sweeper`（单实例） | 无人消费的队列会被判 `failed/no_worker`，孤儿运行被置 `interrupted` | 停该程序；只影响自动清理，不影响执行 |
| `ai_report_worker_heartbeat` 表 + `/api/ai/status` | 外部可判断“有没有 worker 在消费” | 停 sweeper 与前端状态查询；表可保留 |
