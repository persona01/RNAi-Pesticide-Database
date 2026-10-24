# 任务 10：成功结果恢复与连接失败核查

## 已保存片段

| 片段 | 状态 | 请求用时 | 输入字符数 | 原始记录数 |
|---|---|---:|---:|---:|
| 1 | 响应接收中断 | 97.106 秒 | 32,720 | 0 |
| 2 | 成功 | 92.856 秒 | 34,358 | 9 |
| 3 | 成功 | 82.239 秒 | 29,137 | 7 |

三个请求的 attempts 均为 1。第一段并非输入最长的片段，记录不支持直接归因于输入长度。

异常链为 httpcore.RemoteProtocolError → httpx.RemoteProtocolError → openai.APIConnectionError；原始消息为 peer closed connection without sending complete message body (incomplete chunked read)。发生在 HTTP/1.1 响应正文接收阶段，早于应用的 180 秒期限。没有进入模型 JSON 或提取结构校验。

旧请求未保存响应头、上游请求标识和收到的字节数，不能确认发送方是否已经生成模型正文，也不能确定是服务端、服务端网关还是中间网络关闭连接。DeepSeek 官方说明非流式请求在等待期间也会返回空行，因此开始接收 HTTP 正文不等于开始生成实际模型结果。官方所述等待 10 分钟仍未开始推理的关闭规则，与这次 97 秒不符，不能用该规则解释本次异常。来源：https://api-docs.deepseek.com/quick_start/rate_limit/

## 修改与恢复

- 普通片段失败不再阻断其他成功片段的汇总、保存和呈现；全部失败仍报错，用户取消仍阻止发布。
- 失败片段的索引与异常只保存在服务端诊断中，不增加公开的未完成标记。
- 使用任务 10 的既有成功缓存恢复 16 条展示记录、15 个条目；没有新增模型请求，没有覆盖原测速失败报告。任务现在为 done，error_code、error_message、warning_message 均为空。
- 恢复结果：output/reader_task10_recovered_result.json。原始片段统计：output/reader_task10_failure_investigation.json。
- 后续请求记录响应状态、允许的非敏感响应头、首末字节时间、接收字节数及异常原因链。诊断不改变重试规则，不收集认证头，不将不完整响应当作成功结果。
- 本地模拟测试组 reader_window_results：3 passed，退出码 0；无模型或数据库调用。覆盖成功结果可发布、全部失败、取消优先。本次没有重新测速，也没有运行数据库专项或全量测试。
- 恢复后已关闭临时数据库；网页端和后端服务保持停止。
