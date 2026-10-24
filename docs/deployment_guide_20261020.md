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
    location /assets/ {
        expires 1y;
        add_header Cache-Control "public, immutable";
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

UI 冒烟顺序：打开 `/#/ai-workbench` → NEW → ADD MATERIAL 上传一篇 PDF → 等待提取完成 → 报告自动开始 → ANALYSIS REPORT 出内容 → ASSOCIATION ANALYSIS 出网络图。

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
| 后端代码（挂载方式） | 还原文件后 `docker restart rnai-backend` |
| 后端镜像 | 保留上一版镜像 tag，`docker compose up -d` 指定旧 tag |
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
