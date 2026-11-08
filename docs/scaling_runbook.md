# 容量与并发运行手册（2026-10-26）

面向“100 个在线访问者同时浏览、另有少量 AI 作业在后台跑”的场景。文中数字都是 2026-10-26 实测，不是估算。

## 1. 实测基线与结论

| 观测 | 数值 | 说明 |
|---|---|---|
| `/index.html` TTFB | ~1.0 s | 纯静态，说明固定开销在线路，不在应用 |
| `/api/stats/home` TTFB | ~1.07 s | 与 index.html 差 ~60 ms，这 60 ms 才是应用成本 |
| 30 并发 `/api/stats/home` | 墙钟 1.55 s，p50 0.99 s，p95 2.36 s | 16 条线程没有形成长队列 |
| 静态资源吞吐 | 36–79 KB/s | 同一台机器到 jsdelivr/Cloudflare 是 125–300 KB/s |
| 首屏体积 | ~630 KB（gzip 后 ~300 KB） | 入口 JS 224 KB + CSS 200 KB + chunk + 3 个字体各 48 KB |
| `/assets/*.js` 缓存头 | `Cache-Control: max-age=60` | 哈希文件本该缓存一年；每次回访都重下 |

结论：**访问者并发的第一瓶颈是静态资源缓存与线路，不是 Python 聚合。** 先把缓存头和请求次数修掉，再谈线程和连接。

## 2. 已完成（本次提交）

| 项 | 位置 | 验证 |
|---|---|---|
| 首页三个聚合合并为一次请求 | `GET /api/stats/homepage`（`backend/api/stats_routes.py`） | `python scripts/testing/test_router.py --group-id stats_api` |
| 统计接口带 ETag，重复访问返回 304 | 同上，`_cached_json` | 同上（`test_etag_turns_a_repeat_visit_into_304`） |
| 每个 worker 首次请求后台预热统计 | `backend/app.py` 的 `before_request` + `warm_homepage_cache` | 同上（`test_warm_runs_once_per_process`） |
| 前端一次请求供三张图使用 | `src/api/api.js` 的 `fetchHomepageStats`、`HomePage.vue` | `npx quasar build` 通过 |
| 报告改为服务端作业 + 轮询 | `backend/workers/report_worker.py`、`workbenchReportRunner.js` | `--group-id workbench_job`（17 passed） |
| SSE 并发上限（每 worker 6 条） | `SSE_MAX_INFLIGHT`（compose / .env.example） | 配置项，重启后生效 |
| 静态缓存配置片段 | `deploy/nginx/static-cache.conf` | `python scripts/ops/check_static_cache.py` |
| 缓存头检查脚本 | `scripts/ops/check_static_cache.py` | 已在线上跑通（当前 3 项失败，见下） |

线上现状（2026-10-26 22:40 实测）：

```
FAIL  /assets/index-BZGZaAxB.js Cache-Control is 'max-age=60', expected immutable max-age=31536000
ok    /assets/index-BZGZaAxB.js revalidates to 304
FAIL  index.html Cache-Control is '', expected no-store or no-cache
FAIL  /api/stats/homepage answered 404        # 新接口尚未发布到线上
```

## 3. 待执行（需要服务器操作）

### 3.1 应用静态缓存头（约 10 分钟，收益最大）

1. 把 `deploy/nginx/static-cache.conf` 里的 location 块合并进站点配置
   （宝塔：网站 → `172.25.56.243_7966` → 设置 → 配置文件，对应
   `/www/server/panel/vhost/nginx/`）。
2. `nginx -t && systemctl reload nginx`。
3. 验证：

```bash
python scripts/ops/check_static_cache.py --base https://rnaipesticide.tech
```

期望：`/assets/*` immutable、`index.html` no-store、`/api/stats/homepage` 带 ETag 且 304。
回滚：把缓存头改回 `max-age=60` 并 reload；因为文件名带哈希，回滚不会串版本。

同时确认每条静态响应上的 `Set-Cookie: server_name_session=...` 从哪来。它会让公共缓存失效，
找到来源后不要把它加到 `/assets/` 和 `/index.html` 上。

### 3.2 发布新前端与后端

- 前端：`npx quasar build` → 按第 2 节目录约定发布到 `releases/<日期>` 并切换 `current`。
- 后端：`docker compose -f docker-compose.yml up -d --build`（新增 `report-worker`、`report-sweeper`
  与 `SSE_MAX_INFLIGHT`，需要重建；compose **没有**把 `backend/` 挂进 `/app`，只 `restart` 不会带上新代码）。
- 发布后检查：

```bash
docker exec rnai-backend supervisorctl status     # gunicorn、report-worker_00/01、report-sweeper 都应 RUNNING
curl -s -o /dev/null -w '%{http_code}\n' https://<域名>/api/stats/homepage   # 200
curl -s -H 'X-AI-Article-Search-Session: smoke-1' https://<域名>/api/ai/status   # workers_alive 应为 2
```

### 3.3 线程与连接（只在压测显示不够时做）

当前是 `4 worker × 4 线程 = 16`、每进程池 12。扩到 8×8 的改法：

```ini
# backend/config/supervisord.conf: [program:gunicorn] 的 command
command=gunicorn -w 8 -k gthread --threads 8 -b 0.0.0.0:5000 --timeout 120 \
        --graceful-timeout 60 --max-requests 800 --max-requests-jitter 80 \
        --access-logfile - --error-logfile - app:app
```

同时把 `POSTGRES_POOL_MIN_SIZE/MAX_SIZE` 调到 2/10，并加 PgBouncer（下节），否则 8 个进程
×10 条连接会直接顶到 Postgres 的 `max_connections`。

`--max-requests 800` 会让 worker 周期性重启并清空进程内缓存；上了 PgBouncer 后如果缓存成为热点，
再考虑把统计缓存搬到 Redis（见 3.5）。

### 3.4 PgBouncer（transaction 模式）

```ini
; /www/backend/RNAi/pgbouncer/pgbouncer.ini
[databases]
rnai = host=127.0.0.1 port=5432 dbname=<库名>

[pgbouncer]
listen_addr = 0.0.0.0
listen_port = 6432
auth_type = scram-sha-256
auth_file = /etc/pgbouncer/userlist.txt
pool_mode = transaction
max_client_conn = 400
default_pool_size = 40
```

```yaml
# docker-compose.yml 追加
  pgbouncer:
    image: edoburu/pgbouncer:latest
    container_name: rnai-pgbouncer
    restart: unless-stopped
    depends_on: [postgres]
    ports: ["127.0.0.1:6432:6432"]
    volumes:
      - ./pgbouncer/pgbouncer.ini:/etc/pgbouncer/pgbouncer.ini:ro
      - ./pgbouncer/userlist.txt:/etc/pgbouncer/userlist.txt:ro
```

应用侧把 `POSTGRES_HOST/PORT` 改成 `pgbouncer/6432`，并且 **psycopg3 必须关闭服务端预编译**：

```
POSTGRES_DSN=postgresql://<user>:<pass>@pgbouncer:6432/<db>?prepare_threshold=None
```

（或连接参数里设 `prepare_threshold=None`）。不设会报 `prepared statement does not exist`。

验证：

```bash
docker exec rnai-postgres psql -U <user> -d <db> -c \
  "select count(*), state from pg_stat_activity where datname=current_database() group by 2;"
# 应用侧连接数可以到几百，Postgres 侧应稳定在 default_pool_size 附近
```

### 3.5 共享缓存（可选，取决于复测）

进程内缓存的问题：4 个（或 8 个）worker 各一份，重启即冷，`--max-requests` 还会周期性清空。
如果复测发现统计接口仍然占比高，把 `STATS_CACHE` 换到 Redis：

- key：`stats:homepage:v<data_version>`，TTL 300 s；
- 数据维护脚本结束时 bump `data_version`；
- 应用启动时不再需要逐 worker 预热。

没有 Redis 时，当前实现依赖“每 worker 首次请求后台预热”，冷启动只影响每个 worker 的第一个请求。

### 3.6 SQL 下推（需要数据快照，未做）

`/stats/home`、`/stats/pests`、`/stats/genes`、`/stats/radial-tree` 现在把整表读进 Python 再聚合。
可以改成 SQL：

```sql
SELECT "Pest Order" AS name, count(DISTINCT pest) AS value
FROM sigs, regexp_split_to_table("Target Pest", '[;,]') AS pest
WHERE "Pest Order" IS NOT NULL AND "Pest Order" <> ''
GROUP BY 1;
```

但没有线上数据快照就无法证明新旧计数一致。执行前必须先做**对拍**：用同一份数据分别跑旧实现和
新 SQL，逐项比较输出；`normalize_gene_type`（桑基图）是业务规则，不能下推到 SQL。
收益按实测约 50–100 ms/次 + 省掉 DB 全表读，不是数量级变化。

## 4. 复测方法

用 k6，**必须带思考时间**，否则 100 VU 相当于 100 个不间断压测客户端，比真实访问者狠得多：

```javascript
import http from 'k6/http';
import { sleep } from 'k6';

export const options = { vus: 100, duration: '3m' };

export default function () {
  http.get('https://<域名>/api/stats/homepage');
  sleep(5 + Math.random() * 10);           // 5–15 秒思考时间
  if (Math.random() < 0.4) {
    http.get('https://<域名>/api/sigs?page=1&per_page=20');
    sleep(2);
  }
}
```

同时观察：

```bash
docker exec rnai-postgres psql -U <user> -d <db> -c \
  "select count(*), state from pg_stat_activity where datname=current_database() group by 2;"
docker exec rnai-backend sh -c 'ss -tn state established "( sport = :5000 )" | wc -l'
```

验收：

| 指标 | 目标 |
|---|---|
| `/api/stats/homepage` p95（服务器本机 curl） | < 80 ms |
| 端到端首屏 TTFB | < 1.2 s（受线路限制） |
| 100 VU 带思考时间 p95 | < 2 s |
| 5xx | < 0.1% |
| PG 活跃连接 | 不随压测时间上涨 |
| 报告作业 | 提交后 5 秒内有 queued/running 反馈，切页不影响 |

## 5. 明确未做的部分

| 项 | 原因 | 前提 |
|---|---|---|
| SQL 下推 + 物化视图 | 需要线上数据快照做新旧对拍，否则可能改变科学计数 | 导出 `sigs/higs/migs/vigs/others` 快照 |
| Redis 共享缓存 | 需要新依赖与运维项；当前每 worker 预热已覆盖冷启动 | 复测显示统计仍是热点 |
| 8×8 + PgBouncer 上线 | 未做生产压测，盲目扩线程会把压力推到 Postgres | 先按第 4 节测出 16 线程的真实上限 |
| 首屏瘦身（字体子集化、echarts 延迟） | 属于构建配置改动，收益取决于线路 | 3.1 生效后复测首屏 |
