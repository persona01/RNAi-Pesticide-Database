# 生产端首屏变慢初步诊断

日期：2026-06-30

## 现象

当前生产端埋点显示：

- `/sigs` 的 `pageRender` 约 `122232ms`
- `/sigs` 的 `shell pageRender` 约 `122232ms`
- `/sigs` 的 `routeTransition` 约 `6166ms`
- `/sigs` 的 `initial table load` 约 `828ms`
- `/sigs` 的 `visible chart load` 约 `2324ms`

结论先写在前面：这组数据更像是**首帧渲染计时被拖延**，而不是单个表查询或图表接口真的跑到 120 秒。

## 证据

1. `pageRender` 和 `shell pageRender` 数值几乎一致，说明问题发生在同一个渲染完成点，而不是某个子模块各自变慢。
2. `initial table load` 只有 828ms，`visible chart load` 也只有 2.3s，和 120s 不在一个量级。
3. `markPageFrameRendered()` 依赖 `nextTick()` + `requestAnimationFrame()`，如果页面在后台标签页、浏览器节流、主线程长阻塞，`pageRender` 会被显著拉长。

相关代码：

- [src/utils/perfTracker.js](/D:/Profession/RNAi_Database/project/quasar-main/src/utils/perfTracker.js)
- [src/components/perf/RoutePerfFrame.vue](/D:/Profession/RNAi_Database/project/quasar-main/src/components/perf/RoutePerfFrame.vue)
- [src/App.vue](/D:/Profession/RNAi_Database/project/quasar-main/src/App.vue)

## 初步判断

### 1. 更像测量点被拖延，不像 DB 真慢

`pageRender` 的定义决定了它不是“数据请求完成时间”，而是“页面进入可绘制状态的时间”。  
如果路由切换、资源加载、主线程任务、浏览器节流任一环节卡住，埋点就会把这段时间都算进去。

### 2. `/sigs` 首屏 bundle 变重，有放大效应

`/sigs` 走的是 `BaseSearchPage`，它同步引入了：

- `element-plus`
- `vue-easy-lightbox`
- `SearchTableAdapter`
- `papaparse`

再加上图表组件的懒加载，首屏实际要经历更多 chunk 和运行时初始化。

相关代码：

- [src/components/Search/BaseSearchPage.vue](/D:/Profession/RNAi_Database/project/quasar-main/src/components/Search/BaseSearchPage.vue)
- [src/components/Search/SearchTableAdapter.vue](/D:/Profession/RNAi_Database/project/quasar-main/src/components/Search/SearchTableAdapter.vue)
- [quasar.config.js](/D:/Profession/RNAi_Database/project/quasar-main/quasar.config.js)

### 3. 本轮“反爬/可见性”改动引入了真实风险

这轮改动确实把后端路径改重了：

- 所有表查询、facets、stats、search 都叠加了可见行过滤
- 首页统计缓存按可见性 scope 分裂
- `anti_scraping` 在 `before_request` / `after_request` 里插入额外逻辑

这不一定解释 120s，但它确实改变了生产端的请求链路和缓存命中行为。

相关代码：

- [backend/services/data_exposure_policy.py](/D:/Profession/RNAi_Database/project/quasar-main/backend/services/data_exposure_policy.py)
- [backend/services/anti_scraping.py](/D:/Profession/RNAi_Database/project/quasar-main/backend/services/anti_scraping.py)
- [backend/api/data_routes.py](/D:/Profession/RNAi_Database/project/quasar-main/backend/api/data_routes.py)
- [backend/api/stats_routes.py](/D:/Profession/RNAi_Database/project/quasar-main/backend/api/stats_routes.py)
- [backend/app.py](/D:/Profession/RNAi_Database/project/quasar-main/backend/app.py)

### 4. 目前存在一个明确的后端 bug

`/api/search` 里有未定义变量 `normalized_val_to_ids`，会导致搜索请求 500。  
它不是 120s 的直接解释，但说明这轮改动里存在未回收的错误路径。

相关代码：

- [backend/api/search_routes.py](/D:/Profession/RNAi_Database/project/quasar-main/backend/api/search_routes.py)

## 更可能的原因排序

1. 页面首帧埋点被 RAF 节流或主线程阻塞拖后。
2. `/sigs` 首屏 chunk 过重，导致挂载晚。
3. 反爬改动让后端请求路径更复杂，缓存/过滤组合变慢。
4. `search_routes.py` 的 bug 让部分交互直接 500。

## 需要验证的点

1. 用前台活动标签页重跑一次，确认 `pageRender` 是否回落。
2. 抓 HAR，确认是不是某个 JS chunk、CSS、静态 CSV、或 `/api/...` 请求卡住。
3. 查后端日志，看 120s 时间窗里有没有 429、500、CSV 404、chunk 404。
4. 检查生产环境是否把 `DATA_EXPOSURE_LOCK_ENABLED`、`DATA_EXPOSURE_ROW_CAP` 之类变量设成了和预期不同的值。
5. 修复 `search_routes.py` 的未定义变量，再重新测搜索和首屏链路。

## 当前结论

现阶段更像是“首屏渲染计时 + 前端资源加载 + 反爬后端改动”叠加后的问题，而不是单纯数据库性能退化。

