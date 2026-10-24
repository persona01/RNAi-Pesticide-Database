# AI Reader 研究方向预测模块备份记录

## 记录信息

- 备份日期：2026-09-10
- 备份位置：D:\Profession\RNAi_Database\archive\ai-reader-research-direction-20260910
- 备份说明：备份目录位于当前仓库之外，不会被运行时自动加载，也未加入 Python 路径或前端构建入口。
- 备份清单：D:\Profession\RNAi_Database\archive\ai-reader-research-direction-20260910\README.md
- 备份文件数：103 个文件
- 备份基线：删除前的当前工作树内容，包含当时尚未提交的修改。

## 备份对象

### 1. 研究方向预测后端

- 研究方向预测 API：backend/api/research_routes.py
- 研究方向预测仓储：backend/backend_operator/research_repository.py
- 研究方向预测异步任务：backend/workers/research_worker.py
- 研究方向预测智能体：backend/services/research_agents/
- 研究方向预测运行时：backend/services/research_runtime/
- 研究方向预测规则：backend/config/ai_reader_research_rules.json

### 2. 研究方向预测前端

- 研究运行页面：src/pages/ResearchRunPage.vue
- 研究运行结果组件：src/components/Research/ResearchRunResults.vue
- 研究运行客户端：src/components/Research/researchRunClient.js
- 研究运行契约及 fixture：src/contracts/researchRun.js、src/contracts/fixtures/researchRunView.json

### 3. 测试、契约和辅助资料

- 研究方向预测相关后端测试
- 研究方向预测相关前端测试
- 研究方向预测契约导出脚本
- 研究方向预测相关旧版文档、契约和 fixture

### 4. 为后续恢复保留的共享关联分析代码

备份中同时保留了拆分前可能需要参考的共享代码，尤其包括：

- Fact Graph：backend/services/fact_graph/
- Fact Graph 仓储：backend/backend_operator/fact_graph_repository.py
- V16 图工具：backend/services/v16/graph_tools.py
- CPR 及相关 schema：backend/services/ai_reader_pipeline/cpr.py 及关联文件
- 图查询、规划器、数据提供器和契约的原始版本

这些文件属于数据关联分析或其共享基础，不应因删除研究方向预测而删除。

## 删除后的保留范围

当前工作树中保留的数据关联分析代码位置包括：

- backend/services/data_association/
- backend/services/fact_graph/
- backend/backend_operator/fact_graph_repository.py
- backend/services/v16/graph_tools.py
- src/components/DataAssociation/

当前已移除研究方向预测 API、worker、智能体、运行时、Research Run 页面及对应前端契约；AI Reader 主流程和数据关联分析相关 Fact Graph / V16 图证据能力仍保留。

## 后续恢复原则

1. 恢复前先从此备份目录复制到新分支，不直接覆盖当前工作树。
2. 备份目录保持只读性质，不直接作为运行时模块导入。
3. 恢复研究方向预测时，必须重新评估 API、worker、智能体、前端路由、契约、测试注册和配置项。
4. 恢复过程中不得删除或回退 backend/services/data_association/、Fact Graph、V16 图工具及其测试。
5. 如果重新启用数据库访问，需要单独检查仓储、迁移、连接配置和 PostgreSQL 测试门禁；本次删除后的默认运行边界不包含研究方向预测数据库运行。

## 验证记录

- 删除后的旧研究方向预测运行时路径已确认不存在。
- 数据关联分析模块及 Fact Graph / V16 图工具路径已确认存在。
- 相关后端测试、架构守卫、前端 ESLint 和差异格式检查均已通过；未运行 PostgreSQL 集成组。
