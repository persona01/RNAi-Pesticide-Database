# 软件著作权说明书大纲（按现有源代码调整）

本大纲沿用原基础大纲的六章结构，按当前源码的实际技术栈、模块和数据库改写。文中“源码依据”均为项目根目录下的相对路径，写说明书时可直接据此核对功能是否存在；截图须来自实际运行界面。

## 一、与原基础大纲不一致的地方

| 原大纲写法 | 源码实际情况 | 处理方式 |
|---|---|---|
| 前端 Vue、后端 SpringBoot、MySQL + Elasticsearch | 前端 Vue 3 + Quasar；后端 Python Flask；数据库 PostgreSQL 16。没有 Java、MySQL、Elasticsearch | 第 2 章按实际技术栈重写；检索索引是 PostgreSQL 表 `search_index`（`backend/search_index.py`） |
| 数据采集与入库：批量导入、格式校验、元数据自动提取 | 只有单篇 PDF 上传抽取接口，没有 Excel/CSV 批量导入，也没有通用元数据自动提取 | 改为“文献 PDF 抽取入库”，只写已经实现的步骤 |
| 用户与权限管理：角色划分、数据权限控制、操作日志 | 没有登录、注册、角色、权限表。系统用匿名会话标识隔离任务，用限流和反爬保护接口 | 删除该模块；新增“会话、限流与访问防护” |
| 数据审核流程表、数据审核流程 | 没有审核流程表和审核界面；抽取任务表有 `reviewed_at`、`review_note` 两个字段，但没有写入接口。日常数据修正是人工审核后的 SQL 补丁 | 第 4 章删除审核流程表；质量控制单列为 3.7，人工维护按 `docs/data_maintenance.md` 描述 |
| 科研文献 / 实验数据表 | 核心数据是五张按递送方式划分的表：`sigs`、`higs`、`migs`、`vigs`、`others` | 第 4 章按五张表重写 |
| 数据导出与共享：权限内数据共享 | 有单表 CSV/XLSX/ZIP 导出和全库 ZIP 导出；共享只是匿名会话内的任务隔离，没有“按权限共享” | 保留导出，删除权限共享 |
| 接口只列导入、检索、导出三类 | 实际有 33 个普通 HTTP 端点，另有 1 个 SSE 流式端点，分成数据、检索、统计、导出、序列比对、文献抽取、问答、工作台八组 | 第 5 章按真实端点重排，并给出三个典型接口的报文 |

另外，源码里的产品名是 `RNAi-based Pesticide Database`（`package.json` 的 `productName`），版本号是 `0.0.1`。申请表中的软件全称、简称、版本号必须与说明书 1.2 完全一致；如果申请表写的是中文名和 V1.0，应同步修改 `package.json`，不要让说明书里出现两套名称或版本。

`docs/data_maintenance.md` 的冒烟检查里还写着 `GET /api/auth/me`，当前代码没有注册 auth 蓝图，这条检查项已失效，不要照抄进说明书。

## 二、调整后的大纲

### 第 1 章 引言

#### 1.1 软件开发背景

写三件事：RNAi 农药研究的数据分散在大量论文中；不同论文对害虫名称、基因符号、RNA 类型、效率等级的写法不一致；缺少一个按递送方式分类、能按字段检索和统计的数据库。由此说明为什么要开发本软件。

源码依据：`docs/current_database_technical_overview.md`、`docs/paper/rnai_ai_methods_nar_bioinformatics_style.md`（记录定义、五类划分、字段规范化）。

注意：不要写“多源数据融合”“数据中台”这类源码里没有对应实现的说法。

#### 1.2 软件名称与版本号

写申请表上的软件全称、简称、版本号，与封面一致。源码中的名称和版本见 `package.json`，可作为英文名和开发版本的说明，但不要与申请表冲突。

#### 1.3 开发目的与适用范围

开发目的写三条：

1. 把论文中的 RNAi 实验整理成固定字段的结构化记录，保留文献来源；
2. 提供按五类递送方式的浏览、检索、统计和导出；
3. 提供自然语言问答和论文 PDF 辅助抽取，减少人工录入。

适用范围写科研人员、育种与安全评价人员的数据查询和整理。不要写临床诊断、农药登记审批等源码没有的业务。

#### 1.4 主要技术特点

- 五张表共用一套字段注册表，页面按表结构生成列、筛选项和详情分区，不把列写死在页面里；
- 关键词检索走 PostgreSQL 的 `search_index` 表（启用 `pg_trgm`），再用 rapidfuzz 做模糊匹配和“Did you mean”建议；
- 自然语言问答不让模型直接查库：先判定问题类型，再生成结构化计划，经后端校验后只执行只读查询，回答只引用执行得到的证据；
- 文献抽取是异步任务：上传后排队，后台进程按证据窗口抽取，逐字段校验，去重合并，可疑记录进隔离表；
- 首页统计、热图、桑基图和环形分布图都读业务表的真实数据，不由模型生成；
- 接口按请求类别限流，并识别行号探测、搜索枚举和导出意图。

### 第 2 章 总体设计

#### 2.1 系统整体架构

按“浏览器 → nginx → 前端静态资源 + `/api` 反向代理 → Flask → PostgreSQL”写，并单独说明后台进程。

- 前端：Quasar 构建的单页应用，产物在 `dist/spa`，使用 hash 路由，nginx 不需要做 history 回退；
- 后端：Flask 应用，由 gunicorn 以 4 个 worker、每个 4 个线程运行，supervisor 管理；
- 后台进程：三类，共 5 个，分别是文献抽取 worker 2 个、报告 worker 2 个、报告清扫进程 1 个，与 Web 进程分开；
- 数据库：PostgreSQL 16，连接池默认最小 2、最大 8（生产 compose 调到 12）；
- 外部服务：DeepSeek 接口，用于问答规划、回答组织和 PDF 字段抽取。

要明确写出的边界：系统没有 Elasticsearch、MySQL、Redis、消息队列；检索索引是数据库表，任务队列也是数据库表加 `FOR UPDATE SKIP LOCKED` 领取。

源码依据：`backend/app.py`、`backend/config/supervisord.conf`、`backend/docker-compose.yml`、`deploy/nginx/`。

建议配图：一张部署图（浏览器、nginx、前端静态文件、Flask、PostgreSQL、后台 worker 与清扫进程），一张请求路径图。

#### 2.2 技术栈说明

用表格写“层次—技术—版本—用途”：

| 层次 | 技术 | 版本 | 用途 |
|---|---|---|---|
| 前端框架 | Vue 3、Quasar 2 | 3.5、2.18 | 页面、组件、路由 |
| 前端组件 | Element Plus、ECharts、Pinia、axios | 2.10、5.6、3.0、1.x | 表格与下拉、图表、状态、请求 |
| 构建 | Vite（Quasar CLI）、pnpm、Node | Node 20 及以上 | 开发与打包 |
| 后端 | Python、Flask、gunicorn | 3.13、3.x、22.x | HTTP 接口 |
| 数据访问 | psycopg 3、psycopg_pool | 3.2 | 连接池与 SQL 执行 |
| 数据库 | PostgreSQL、pg_trgm | 16 | 业务数据、检索索引 |
| 文档处理 | pypdf、PyMuPDF、pytesseract | 见 requirements | PDF 解析与 OCR |
| 表格导出 | pandas、openpyxl、csv | 见 requirements | XLSX、CSV、ZIP |
| 模型接口 | DeepSeek（OpenAI 兼容 SDK） | 可配置 | 规划、抽取、回答 |

源码依据：`package.json`、`backend/requirements.txt`、`backend/Dockerfile`。

#### 2.3 软硬件运行环境

- 服务器：Linux，Docker 与 Docker Compose v2；CPU、内存、磁盘按实际部署填写，本大纲不虚构数值。可写配置依据：gunicorn 4×4 并发、连接池上限 12、单文件上传上限 100 MB、PDF 页数上限 120；
- 开发与构建：Node 20/22、pnpm、Python 3.13；
- 数据库：PostgreSQL 16，容器端口只绑定 `127.0.0.1:5432`；
- 后端端口：`127.0.0.1:5000`，由 nginx 转发；
- 浏览器：Chrome/Edge 115 及以上、Firefox 115 及以上、Safari 14 及以上（`quasar.config.js` 的构建目标）；
- 网络：对外只开 80/443，由 nginx 终止 TLS。

#### 2.4 整体业务流程

写四条链路，各配一张流程图：

1. 文献入库：上传 PDF → 校验扩展名、文件签名、大小、页数、每日配额、并发配额 → 保存并计算 SHA-256 → 写入任务表排队 → 后台 worker 领取 → 解析、分类、选证据窗口、抽取、资格判定、字段校验、去重合并 → 写候选表和投影表 → 前端轮询查看；
2. 数据浏览：选表 → 读表结构和筛选项 → 关键词、过滤、排序、分页 → 打开详情 → 导出；
3. 自然语言问答：问题 → 限流和会话门控 → 能力判定 → 规划 → 编译校验 → 只读工具执行 → 证据判定 → 回答 → SSE 推送；
4. 分析工作台：建 workspace → 加材料 → 查看阅读进度 → 生成报告 → 看证据和关联网络 → 继续追问。

四条链路的共同点要写清楚：结构化数据留在后端，前端只负责展示，模型只负责理解意图和组织语言。

### 第 3 章 核心功能模块设计

每个模块按“入口与界面—操作步骤—处理逻辑—输出与异常”四段写，配 1 到 2 张截图。以下十节按实际页面和接口划分。

#### 3.1 首页与全局检索入口

- 首页一次请求 `/api/stats/homepage` 取回三组聚合：左侧入口统计（害虫、目、基因、条目、参考文献数量）、右侧五类记录数、害虫目到物种的分布；
- 物种卡片使用页面内置的五个目，每个目下的物种数量来自聚合里的 `speciesData`；
- 两个环形分布图（组件文件名为 `sunburst.vue`）分别按目统计害虫数、按基因类型统计基因数；桑基图最多选 4 个字段，展示字段值之间的流向；
- 首页搜索框输入时请求 `/api/search`，显示各表命中数和模糊建议，点结果进入对应表；
- 聚合结果缓存 60 秒，带 ETag，重复访问返回 304；每个后端 worker 在收到第一个请求时，用后台线程预热一次首页缓存。

源码依据：`src/pages/home/HomePage.vue`、`src/components/charts/sunburst.vue`、`src/components/charts/sankey.vue`、`backend/api/stats_routes.py`。

截图建议：首页首屏、物种卡片与图表区、首页搜索下拉。

#### 3.2 分类数据浏览与检索

- 五张表各自有列表页，页面结构相同，列由 `/api/{table}/schema` 返回，不在前端写死；
- 关键词搜索可锁定某一列（列选择器上的锁图标），也可以选多列联合搜索；
- 筛选项来自 `/api/{table}/facets`，取当前表真实取值，支持单选和多选；
- 支持排序、分页、列显隐、搜索历史（浏览器本地保存）；
- 表格底部可导出当前筛选结果为 XLSX 或 CSV；
- 从 AI 回答跳转过来时，页面顶部显示“AI context”标签，点标签把回答里的筛选条件应用到表格。

源码依据：`src/components/Search/BaseSearchPage.vue`、`src/components/Search/SearchTableAdapter.vue`、`backend/api/data_routes.py`、`backend/search_index.py`、`backend/schema_service.py`。

异常要写：搜索索引未就绪时接口返回 503 和 `INDEX_NOT_READY`；表名不合法返回 400。

截图建议：SIGS 列表页（展开筛选项）、列选择器、导出菜单。

#### 3.3 记录详情与序列分析

- 详情页按 `/api/{table}/{row_id}` 取一条记录，按表结构分成“靶标害虫、RNA 农药、靶标基因、RNA 预测、实验条件、RNAi 效应、其他”等区块；
- RNA 序列与 mRNA 序列可做匹配高亮，接口是 `POST /api/highlight_sequence`，会把 U 当作 T、忽略空白字符后定位；
- 二级结构用 fornac 在页面绘制，数据来自 MFE 和 Centroid 两个字段；
- BLAST 页面提交序列后调用 `POST /api/blastn`，实际算法是 Smith-Waterman 局部比对，可调匹配分、错配罚分、gap 开口罚分、gap 延伸罚分和返回条数。

写这一节时务必说明：界面叫 BLAST，实现是 Smith-Waterman，不是 NCBI BLAST，也不连接外部比对服务。

源码依据：`src/components/DetailPage/BaseDetailPage.vue`、`src/components/DetailPage/RNAStructureGraph.vue`、`backend/api/sequence_routes.py`、`backend/services/sequence_service.py`。

截图建议：一条 SIGS 记录详情、序列高亮、二级结构图、BLAST 结果。

#### 3.4 数据可视化

- 列表页下方有两组热图：第一组按害虫目和基因类型统计记录数，点击某个格子可下钻到该目下“物种 × 基因类型”的视图；第二组把 GC 含量、RNA 长度分别与敲低效率交叉统计，实际是左右两个热图；数据都来自 `/api/{table}/heatmap_light`；
- 图表组件懒加载，进入可视区域才请求，避免首屏卡顿；
- 桑基图和环形分布图见 3.1，本节只写表内热图和交互方式（悬停看数值、图例筛选）。

源码依据：`src/components/charts/heatmap_type.vue`、`src/components/charts/HeatmapGCLen.vue`、`backend/analytics.py`、`backend/api/data_routes.py`。

#### 3.5 数据导出

- 单表导出：`GET /api/download/{table}/{fmt}`，`fmt` 可为 `csv`、`xlsx`、`zip`；可带当前的关键词、列、排序和过滤条件；
- 全库导出：`GET /api/download/all`，把五张表各导成一个 CSV，打成一个 ZIP；
- CSV 写 UTF-8 BOM，Excel 直接打开不乱码；单表导出会去掉 `row_id`，全库导出按原表全部列写出；
- CSV 采用流式输出，每 5000 行写一次，避免大表占满内存；
- 当数据暴露锁定开启时，下载接口返回 403，前端显示“Downloads are disabled in production.”。

源码依据：`backend/api/export_routes.py`、`src/pages/download/DownloadPage.vue`、`src/api/api.js`。

截图建议：下载页、列表页导出菜单。

#### 3.6 文献 PDF 抽取入库

这是原大纲“数据采集与入库”的替代模块，只写已经实现的能力。

- 入口：AI Reader 页面，选择 PDF 上传；
- 上传校验：必须是 `.pdf`，文件头必须是 `%PDF-`，大小不超过 100 MB，页数不超过 120，同一会话每天最多 20 个任务、同时最多 2 个任务；
- 任务：写 `downstream_reference_submissions`，状态包括排队、重试中、处理中、完成、失败、取消；前端按任务号轮询进度，可取消，失败或取消后可重试；
- 后台处理：解析 PDF 文本 → 判断是否与 RNAi 农药相关并归入五类之一 → 按关键词和章节位置给页面打分，选证据窗口 → 逐窗口让模型按字段 schema 抽取 → 按配置执行资格判定（`judge` 模式下排除对照、安全性、非靶标实验）→ 按字段注册表校验枚举和发育阶段 → 去重、按“害虫+基因+RNA 类型”合并，条件冲突则保留多条 → 写候选表、证据变体表、投影表和事实图；
- 隔离：记录级不合格（例如缺靶标基因）写入 `downstream_reference_quarantined_candidates`，保留原因和 gate 级别，供人工复核；字段校验和资格判定的细节见 3.7；
- 结果展示：页面显示分类理由、抽取记录和原始 PDF 预览；
- 重要边界：抽取结果写入候选表和投影表，不自动写入五张核心表；核心表数据由人工复核后按 `docs/data_maintenance.md` 执行审核过的 SQL 补丁。

源码依据：`src/pages/Tools/DocumentExtractionPage.vue`、`backend/api/ai_article_search_routes.py`、`backend/workers/ai_article_search_worker.py`、`backend/services/ai_article_search_processor.py`、`backend/services/ai_reader_pipeline/`、`backend/backend_operator/ai_article_search_db.py`。

截图建议：上传页、任务进度、抽取结果表、PDF 预览。

#### 3.7 数据质量控制

这一节替代原大纲的“数据质量控制模块”，写抽取和入库前后的校验、判定、合并与隔离，不写在线审核流程。

- 字段级校验：按 `schema_registry.json` 的 `ai_reader_validation` 执行。RNA 类型只接受 dsRNA、siRNA、hpRNA、miRNA，别名先归一；敲低效率、表型效能是受控枚举；发育阶段统一为 Egg、Larva/Nymph、Pupa、Adult，并保留龄期；校验不通过的字段置空并记录原因，原值不进入投影。
- 实验资格判定：由环境变量 `AI_READER_ELIGIBILITY_MODE` 控制。设为 `judge` 时，逐条按实验用途判定为合格（intended_target、independent_target、eligible_optimization）、不合格（阴性对照、阳性对照、水对照、溶剂对照、未处理对照、仅载体对照、比较组、安全性、非靶标等）或不确定；合格和不确定的候选进入投影，不合格的不进入。判为不合格但引文无法在原文定位时，降为不确定，避免误删。设为 `frozen` 时跳过判定，全部候选进入投影。
- 记录去重与合并：同一任务内先去掉完全重复记录；再按“靶标害虫 + 靶标基因 + RNA 类型”判断是否同一实验单元，条件不冲突就合并互补字段；剂量、时长、发育阶段、递送材料、表型或效能冲突时保留多条。
- 隔离：记录级不合格（例如缺靶标基因）写入 `downstream_reference_quarantined_candidates`，保留原因和 gate 级别；字段级问题记录在投影的 `validation_status` 和 `review_flags_json` 中。
- 人工复核：任务表预留 `reviewed_at`、`review_note`，当前版本没有复核写入接口；核心表数据由维护人员按 `docs/data_maintenance.md` 执行审核过的 SQL 补丁。
- 运行期检查：心跳超过 90 秒未更新即判定任务中断；抽取异常写错误报告；任务保存阶段、进度和错误码，便于排查。
- 要写明的边界：没有异常值统计页面，没有在线审核流程，不要写成已有功能。

源码依据：`backend/services/ai_reader_pipeline/field_validation.py`、`backend/services/ai_reader_pipeline/eligibility_judge.py`、`backend/services/ai_reader_pipeline/cpr.py`、`backend/services/ai_reader_pipeline/policy.py`、`backend/services/ai_article_search_processor.py`、`docs/data_maintenance.md`。

#### 3.8 自然语言问答

- 入口：页面右下角对话组件和独立问答页；
- 协议：`POST /api/ai/chat/stream`，返回 SSE，事件类型为 `status`、`tool_started`、`content_delta`、`complete`、`failed`，每 5 秒发一次心跳；
- 流程：判定问题要不要查库 → 生成结构化计划 → 编译器把字段别名、表别名换成注册表里的规范名 → 校验表名、字段、操作符、过滤值、只读性 → 执行只读查询 → 把结果封装成证据 → 判定证据是否覆盖问题 → 只用被接受的证据组织回答；
- 回答类型：`answer`、`data_result`、`clarification`、`navigation`、`error`；数据类回答附带表格和可跳转的筛选标签；
- 限制：默认每 IP 每分钟 8 次、每天 100 次（生产 compose 把每日上限设为 10000），同时限制单个会话和全局在途请求数。

源码依据：`backend/api/ai_routes.py`、`backend/services/ai_assistant/`、`backend/services/ai_service.py`、`src/pages/Tools/AssistantPage.vue`、`src/components/AIassistant/`。

截图建议：问答页完整回答、带表格的回答、证据不足时的提示。

#### 3.9 分析工作台

- 工作区按匿名会话隔离，读写都带 `X-AI-Article-Search-Session` 头；保存时用 `expected_revision` 做乐观锁，版本不一致返回 409；
- 材料类型：论文、表格、文本、数据库记录、实验；
- 加入论文材料后显示阅读进度；报告是队列任务，请求只入队，由后台 worker 领取，可取消；
- 报告完成后显示结论、证据抽屉和关联网络；网络分析按内容哈希缓存结果；
- 报告状态：`pending`、`running`、`completed`、`failed`、`cancelled`、`interrupted`；报告最长运行 600 秒；清扫进程按心跳回收中断任务。

源码依据：`src/pages/Tools/AnalysisWorkbenchPage.vue`、`backend/api/ai_workbench_routes.py`、`backend/backend_operator/ai_workbench_repository.py`、`backend/services/workbench/`、`backend/workers/report_worker.py`、`backend/workers/report_sweeper.py`。

截图建议：工作台三栏布局、阅读进度、报告与证据抽屉。

#### 3.10 会话、限流与访问防护

原大纲“用户与权限管理”的替代模块，写实际存在的机制，不要写成账号体系。

- 站点在数据暴露锁定开启时下发 `rnai_access_session` 会话 Cookie；服务端用 IP、Cookie 和 User-Agent 的哈希作为请求方标识；
- 反爬层按请求类别限流：问答每分钟 20 次、序列比对 12 次、下载 5 次、搜索 45 次、聚合 60 次、详情 80 次、普通数据 90 次、静态资源 180 次；其中问答接口自身还有每 IP 每分钟 8 次、每天 100 次的限制；
- 识别异常行为：5 分钟内访问超过 35 个不同行号判定为行号探测，5 分钟内提交超过 40 个不同搜索词判定为搜索枚举，命中后封禁 10 分钟；
- 问答里出现下载、导出、列出全部等意图时记一次警告，累计 3 次封禁 10 分钟；
- 拒绝访问源码、配置、日志等敏感路径，返回 404；
- 生产环境校验 CORS 白名单，不允许 `*`；错误响应只返回通用信息，不暴露堆栈和 SQL。

源码依据：`backend/services/anti_scraping.py`、`backend/services/request_limiter.py`、`backend/services/data_exposure_policy.py`、`backend/services/client_identity.py`。

### 第 4 章 数据库结构设计

#### 4.1 设计说明

- 数据库为 PostgreSQL 16；列名直接使用业务名称并保留大小写（如 `Target Pest`），查询时统一加双引号；
- 五张业务表共用一组公共字段，各自另有专有字段；
- 每张表有 `row_id` 作为行标识，`ID` 作为业务编号；
- 字段的语义、别名、枚举和角色由 `backend/config/schema_registry.json` 管理；物理列以 `information_schema.columns` 为准，两者不是一一对应，个别表还有注册表未列出的列（如 `Time Post-Application`、`GenBank/Accession`）。

#### 4.2 五张业务表

先列公共字段，再列各表专有字段。

公共字段（各表按需取舍）：

| 字段 | 类型 | 用途 |
|---|---|---|
| row_id | 行标识 | 表内唯一行号，接口详情和导出定位用 |
| ID | 文本 | 记录业务编号，页面展示 |
| Target Pest | 文本 | 靶标害虫 |
| Pest Order | 文本 | 害虫所属目 |
| Pest Developmental Stage | 文本 | 发育阶段，枚举加龄期 |
| Pest Taxonomy ID | 文本 | 害虫分类学编号 |
| Target Gene | 文本 | 靶标基因 |
| Gene Type | 文本 | 基因类型 |
| Gene Function | 文本 | 基因功能 |
| RNA Type | 文本 | dsRNA、siRNA、hpRNA、miRNA |
| RNA Production Method | 文本 | RNA 生产方式 |
| RNA Pesticide sequence | 文本 | RNA 农药序列 |
| mRNA Sequence | 文本 | 靶标 mRNA 序列 |
| MFE Secondary Structure | 文本 | 最小自由能二级结构 |
| Centroid Secondary Structure | 文本 | 质心二级结构 |
| RNA Length | 整数（注册表声明） | RNA 长度 |
| GC Content | 文本 | GC 含量 |
| Knockdown Efficiency | 文本 | 敲低效率，High/Medium/Low |
| Relative mRNA Level | 文本 | 相对 mRNA 水平 |
| Phenotype | 文本 | 表型 |
| Phenotypic Result | 文本 | 表型结果 |
| RNAi Efficiency on Phenotype | 文本 | 表型层面的 RNAi 效能 |
| Experimental Environment | 文本 | 实验环境 |
| Duration | 文本 | 处理时长 |
| Reference | 文本 | 文献引用 |
| Notes | 文本 | 备注 |

各表专有字段：

| 表 | 记录类别 | 专有字段 |
|---|---|---|
| sigs | 喷洒诱导基因沉默 | Delivery Material、Feeding Material、Dosage、Accession |
| higs | 宿主诱导基因沉默 | Transgenic Plant、Plant Taxonomy ID、Transformation Method、Expression System、Vector、`Transgenic  Site`（源码中为两个空格）、Accession |
| migs | 微生物诱导基因沉默 | Microbe、Microbe Category、Microbe Taxonomy ID、Vector、Yield、Feeding Material、Dosage、Application Method、Accession、Time Post-Application |
| vigs | 病毒诱导基因沉默 | Virus、Virus Taxonomy ID、Vector、Target mRNA Sequence、Feeding Material、Application Method、GenBank/Accession |
| others | 其他 RNAi 策略 | Delivery Material、Feeding Material、Dosage、Application Method、Accession |

#### 4.3 检索索引表

`search_index`：`table_name`、`row_id`、`column_name`、`display_value`、`normalized_value`、`value_hash`，主键为 `table_name`、`row_id`、`column_name`、`value_hash` 四列。每张表每个可搜索字段的每个不同取值存一行，用于关键词命中、计数和建议；依赖 `pg_trgm` 扩展做模糊匹配。索引在容器启动时由初始化脚本检查，为空或显式指定重建时才构建，请求处理中不重建。

#### 4.4 文献抽取相关表

| 表 | 用途 | 主要字段 |
|---|---|---|
| downstream_reference_submissions | 抽取任务 | id、session_id、source_file、category、file_path、sha256、status、stage、progress、attempt_count、next_retry_at、is_irrelevant、classification_reasoning、result_json、error_code、error_message、warning_message、heartbeat_at、reviewed_at、review_note、各时间戳 |
| downstream_reference_entries | 按基因和序列聚合的条目 | submission_id、entry_id、target_genes_json、rna_sequence、sequence_status、categories_json、validation_status、review_flags_json |
| downstream_reference_evidence_variants | 证据变体 | submission_id、evidence_variant_id、entry_id、candidate_id、category、record_json、source_pages_json、owner_binding_json、gate_decisions_json |
| downstream_reference_quarantined_candidates | 隔离候选 | submission_id、candidate_id、category、record_json、source_pages_json、reason、gate_level |
| downstream_reference_projections | 规范化投影 | submission_id、projection_id、entry_id、evidence_variant_id、category、projected_record_json、validation_status、policy_version |
| downstream_reference_logs | 任务动作日志 | submission_id、action、operator_name、detail、created_at |
| ai_reader_windows | 抽取窗口检查点 | submission_id、window_index、signature、payload、updated_at |

写表间关系：任务 1 对多条目、证据变体、隔离候选、投影和日志，删除任务时级联删除。

#### 4.5 工作台与报告表

| 表 | 用途 | 主要字段 |
|---|---|---|
| ai_workspaces | 工作区 | id（UUID）、owner_session_id、title、revision、state_json、created_at、updated_at |
| ai_analysis_reports | 分析报告任务 | id、workspace_id、status、input_snapshot_json、result_json、error_json、run_requested_at、cancel_requested、stage、stage_detail、heartbeat_at、worker_id、deadline_at、各时间戳 |
| ai_network_analyses | 网络分析缓存 | report_id、content_hash、result_json、created_at |
| ai_report_worker_heartbeat | 报告进程心跳 | worker_id、seen_at |

#### 4.6 事实图与实体表

用于把抽取结果组织成可追溯的知识图，不修改五张业务表：

- `fact_graph_builds`、`fact_graph_publications`：一次构建及其发布指针；
- `fact_graph_nodes`、`fact_graph_sources`、`fact_graph_edges`、`fact_graph_edge_sources`：节点、来源、边及边的来源；
- `canonical_entities`、`fact_graph_entity_links`：规范实体与局部实体的对应；
- `entity_normalization_latest`、`entity_normalization_hits`：实体规范化结果与命中记录（见 `backend/migrations/001_entity_normalization.sql`）。

#### 4.7 表间关系与不存在的数据表

要明确写：系统没有用户表、角色表、权限表、审批流表、通用操作审计表。任务表里的 `user_id` 字段当前保留但写空；`downstream_reference_logs` 只记录抽取任务的动作和操作者名，不是登录审计。

### 第 5 章 接口设计

#### 5.1 通用约定

- 统一前缀 `/api`，除文件下载外都返回 JSON；
- 成功返回业务对象，错误返回 `{"error": "..."}`，部分接口附带 `code`；
- 分页参数 `page`、`per_page`，返回 `total`、`page`、`per_page`；
- 表名只能是 `sigs`、`higs`、`migs`、`vigs`、`others`；
- 过滤条件用 `filters` 传 JSON 字符串，格式为 `{"列名": ["值1", "值2"]}`；
- 限流返回 429，反爬层同时带 `Retry-After`，问答接口在响应体中给 `retry_after_seconds`；搜索索引未就绪返回 503 和 `INDEX_NOT_READY`；
- 文献抽取和工作台接口需要 `X-AI-Article-Search-Session` 请求头。

#### 5.2 接口清单

| 分组 | 方法与路径 | 说明 |
|---|---|---|
| 数据 | GET `/api/{table}` | 分页查询，参数 page、per_page、q、column、fields、filters、sort_by、sort_order |
| 数据 | GET `/api/{table}/facets` | 取指定列的真实取值，参数 columns |
| 数据 | GET `/api/{table}/schema` | 返回列、详情分区、搜索列和默认列 |
| 数据 | GET `/api/{table}/{row_id}` | 单条记录 |
| 数据 | GET `/api/{table}/heatmap_light` | 两组热图汇总 |
| 检索 | GET `/api/search` | 各表命中数与建议，参数 q、column |
| 检索 | GET `/api/fuzzy-search` | 模糊匹配，参数 q、table、column、threshold |
| 检索 | POST `/api/highlight_sequence` | 序列匹配位置，参数 rna_seq、mrna_seq |
| 序列 | POST `/api/blastn` | Smith-Waterman 比对，参数 querySequence、selectedDatabases、matchScore、mismatchPenalty、gapOpenPenalty、gapExtendPenalty、resultsCount、sequenceTarget |
| 统计 | GET `/api/stats/homepage` | 首页三组聚合 |
| 统计 | GET `/api/stats/home` | 首页入口统计 |
| 统计 | GET `/api/stats/pests` | 各害虫目的物种数 |
| 统计 | GET `/api/stats/genes` | 各基因类型的基因数 |
| 统计 | GET `/api/stats/radial-tree` | 目到物种的层级数据 |
| 统计 | GET `/api/stats/sankey` | 桑基图，参数 fields，最多 4 个 |
| 导出 | GET `/api/download/{table}/{fmt}` | fmt 为 csv、xlsx、zip |
| 导出 | GET `/api/download/all` | 五张表打包 ZIP |
| 抽取 | POST `/api/AI_article_search/extract` | 上传 PDF，返回 202 和 task_id |
| 抽取 | GET `/api/AI_article_search/tasks/{id}` | 任务状态与结果 |
| 抽取 | POST `/api/AI_article_search/tasks/{id}/cancel` | 取消任务 |
| 抽取 | POST `/api/AI_article_search/tasks/{id}/retry` | 重试失败或取消的任务 |
| 抽取 | GET `/api/AI_article_search/tasks/{id}/source` | 取原始 PDF |
| 问答 | POST `/api/ai/chat/stream` | SSE 流式问答 |
| 工作台 | POST/GET `/api/ai/workspaces` | 新建、列出工作区 |
| 工作台 | GET/PUT `/api/ai/workspaces/{id}` | 读取、保存工作区 |
| 工作台 | GET `/api/ai/status` | 报告队列和进程状态 |
| 工作台 | POST `/api/ai/workspaces/{id}/reports` | 创建报告 |
| 工作台 | POST `/api/ai/workspaces/{id}/reports/{report_id}/run` 与 `/cancel` | 运行、取消报告 |
| 工作台 | GET `/api/ai/workspaces/{id}/reports/{report_id}` | 报告结果 |
| 工作台 | GET `.../reports/{report_id}/match-network`、POST `.../reports/{report_id}/network-analysis` | 关联网络、网络分析 |

#### 5.3 典型接口示例

**（1）分类数据查询**

```
GET /api/sigs?page=1&per_page=20&q=dsRNA&column=RNA%20Type&sort_by=ID&sort_order=asc&filters=%7B%22Pest%20Order%22%3A%5B%22Lepidoptera%22%5D%7D
```

返回：

```json
{
  "data": [{"ID": "...", "Target Pest": "...", "Pest Order": "Lepidoptera"}],
  "total": 123,
  "page": 1,
  "per_page": 20
}
```

写清楚：列表接口在返回前把空值统一替换为 `"N/A"`；`Reference` 字段会去掉 HTML 标签并合并空白。

**（2）文献上传**

```
POST /api/AI_article_search/extract
X-AI-Article-Search-Session: <会话标识>
Content-Type: multipart/form-data
```

表单字段 `file` 为 PDF。成功返回 202：

```json
{"message": "Task queued", "task_id": 42, "status": "queued"}
```

失败返回 400（格式或签名不对）、413（超过大小或页数）、429（超过每日或并发配额）。

**（3）流式问答**

```
POST /api/ai/chat/stream
Content-Type: application/json

{"messages": [{"role": "user", "content": "Which genes were tested against Lepidoptera?"}], "session_id": "..."}
```

返回 `text/event-stream`，每一帧是 `sequence`、`event` 和 `payload`；`complete` 帧的 payload 是完整回答对象，包含 `kind`、`content`、`markdown`、`sources`、`data_results`、`searchable_focus`。

#### 5.4 错误与状态码

列出实际使用到的状态码：400 参数或会话缺失，403 下载被关闭，404 记录或任务不存在，409 工作区版本冲突或任务状态已变，413 文件过大，429 限流或配额，500 服务器错误，503 索引未就绪或数据库不可用。

### 第 6 章 安装与运行说明

#### 6.1 部署环境要求

Docker 24 及以上、Docker Compose v2、Linux 服务器、Node 20 及以上（只用于构建前端）、可访问 DeepSeek 接口的网络。数据库为 PostgreSQL 16，数据已打进 `rnai-postgres-data:16` 镜像，容器重建会回到镜像内的状态。

#### 6.2 安装部署步骤

1. 进入 `backend`，复制 `.env.example` 为 `.env`，填写 `POSTGRES_DB`、`POSTGRES_USER`、`POSTGRES_PASSWORD`、`DEEPSEEK_API_KEY`、`CORS_ALLOWED_ORIGINS`；
2. 执行 `docker compose up -d --build`，启动 `rnai-postgres` 和 `rnai-backend`；
3. 容器入口在 production 下自动执行 `python -m scripts.init_runtime`，准备检索索引、读者表和工作台表；
4. 前端执行 `pnpm install`、`pnpm build`，把 `dist/spa` 发布到 nginx 静态目录；
5. 按 `deploy/nginx/` 的示例配置 nginx，`/api` 反代到 `127.0.0.1:5000`，流式接口关闭缓冲、延长超时；
6. 重启 nginx。

#### 6.3 启动与验证方法

- `docker compose ps` 看两个容器是否在运行、postgres 是否 healthy；
- `docker exec -it rnai-backend supervisorctl status` 看 gunicorn、两个抽取 worker、两个报告 worker、一个清扫进程；
- `curl http://127.0.0.1:5000/api/sigs?per_page=1` 返回一条记录；
- `curl http://127.0.0.1:5000/api/stats/homepage` 返回三组聚合；
- 打开首页，检查图表和搜索下拉；上传一篇 PDF，检查任务进度到完成；
- 提一个问答，检查 SSE 是否逐步输出并正常结束。

#### 6.4 常见问题与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| 列表页提示索引未就绪（503） | `search_index` 为空或未构建 | 执行 `python -m scripts.init_runtime`，必要时加 `--rebuild` |
| 接口 500，日志提示连接池不可用 | 数据库未启动或连接参数错误 | 检查容器健康、`.env` 中的地址和密码、连接池上限 |
| 上传返回 413 | 文件超过 100 MB 或 120 页，或 nginx 限制过小 | 调大 `client_max_body_size`，确认后端上限 |
| 请求返回 429 | 触发分类限流或每日配额 | 按响应中的 `Retry-After` 或 `retry_after_seconds` 等待，或调整限流配置 |
| 报告一直 pending | 报告 worker 或清扫进程未启动，或心跳过期 | 看 `supervisorctl status` 和 `/api/ai/status` |
| 问答中途断开 | nginx 缓冲或超时 | 关闭 `proxy_buffering`，把读写超时调到 900 秒 |
| 下载返回 403 | 数据暴露锁定开启 | 按部署策略调整 `DATA_EXPOSURE_LOCK_ENABLED` |
| 论文被判为不相关、结果为空 | 分类判定不相关，属正常结果 | 在页面查看分类理由，不要当故障处理 |
| 生产启动报 CORS 错误 | 未设置白名单或写了 `*` | 设置具体域名 |

## 三、编写时的检查清单

- 说明书里出现的每个功能，都能在本大纲的“源码依据”里找到对应文件；
- 不写 SpringBoot、Java、MySQL、Elasticsearch、Redis、消息队列、Kubernetes；
- 不写用户注册登录、角色权限、审批流、通用审计日志；
- 不写 Excel/CSV 批量导入、元数据自动提取；
- 不写抽取结果自动写入五张核心表；
- 不把 Smith-Waterman 说成 NCBI BLAST；
- 软件名称、版本号在封面、1.2、页眉页脚和申请表中保持一致；
- 截图用实际运行界面，界面为英文时说明文字仍用中文，并在图注中写清页面名称。
