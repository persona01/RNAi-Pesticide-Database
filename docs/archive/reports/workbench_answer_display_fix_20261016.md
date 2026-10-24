# 问答思考模式与报告页面显示修复

## 问答

`assistant_help.call_answer_llm` 原来未指定 thinking，现对 DeepSeek V4 / Flash 显式发送 disabled。数据库问答经 V16 Composer 输出时也默认 disabled，可由 V16_COMPOSER_THINKING 配置；工作台完整报告撰写仍保留原有设置。规划与证据审查的 disabled 设置继续有效。

前次完整流程的报告追问被当作新数据库查询，最终引用报告中的旧证据编号时无法通过当前新证据集合校验。现对携带服务器核对过的报告/论文摘录的问题，默认直接解释摘录；只有用户问题同时指定数据库来源和检索、比较等操作时，才查询新数据库证据。序列计算继续走原有工具和证据审查。

报告默认摘录还存在总大小超过 28,000 字符而报 422 的问题，已按总大小缩减自动选择的摘录集合并声明 truncated；显式选择过大的证据集合仍报错，原始报告不变。

针对报告 b8ef741a-d715-41aa-aecd-3de08b8db681 重新测试三题：研究对象与靶基因概括、关联是否证明药效、优先补做哪项实验。耗时分别 3.708 / 5.577 / 6.013 秒，均由 v16_answer 返回 complete，依据报告摘录作答。

## 前端

AnalysisReport 原来只渲染 overview；该报告 overview.conclusions 为空，scope_summary 又被通用字段过滤器隐藏，实际 findings 从未渲染，造成空白。现显示范围说明、发现、数据库比较、后续实验建议以及方法与限制五个部分，引用仍使用原有证据检查。

打开已保存工作台时现在恢复最近一份 completed 报告，避免只恢复材料或默认选到失败的最新尝试。页面初始化同样优先已完成报告。关联图默认优先选取数据中明确返回拉丁学名的论文记录，URL 显式指定的记录优先；不推断缩写与学名对应关系。

## 验证

- backend groups：workbench_answer_policy + v16_stage_latency，21 passed，退出码 0。
- backend live group：workbench_live_flow，从已保存本轮报告继续测试关联接口和三个追问，1 passed，退出码 0；未重新读取 PDF 或再次生成报告。
- 前端状态测试：analysisWorkbench.test.js，15 passed，退出码 0；包含新一次失败尝试存在时恢复最近成功报告的检查。
- ESLint 检查三个修改的 Vue/JS 文件，退出码 0。
- 使用 Chrome/Edge 无头浏览器访问真实本地网页和接口，未模拟 API；测试初次打开、刷新后恢复报告以及切换关联分析。实际报告有 6,622 字符、五个部分；默认选中记录得到 122 条匹配，图显示前 12 个节点，无浏览器脚本异常。显式选择本轮测试的另一条论文记录也可显示 715 条匹配。
- 未运行数据库专项组或全量测试。

截图与浏览器结果：output/workbench_display_check/。三题完整回答：output/workbench_full_flow_20261016_220907/question_1.json 至 question_3.json。
