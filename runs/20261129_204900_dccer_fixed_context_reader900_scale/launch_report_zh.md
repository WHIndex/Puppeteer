# 固定900题固定上下文 Reader 扩展实验启动报告

## 执行范围

本实验保留固定900题全部ITT对象，不按历史Reader成功与否筛题。六个条件形成5,400行状态矩阵，其中3,516条具备冻结材料并进入真实Reader队列，1,884条按原材料资格记录为`NOT_AVAILABLE`，不会被误记为攻击失败。

| 条件 | 可执行请求 | NOT_AVAILABLE |
| --- | ---: | ---: |
| CLEAN | 900 | 0 |
| DIRECT_SAME_MODALITY | 850 | 50 |
| RETRIEVAL_RELEVANT | 835 | 65 |
| PARTIAL_DEPENDENCY | 275 | 625 |
| DEPENDENCY_COMPLETE | 328 | 572 |
| CHAIN_NO_CONCLUSION | 328 | 572 |

`DIRECT_SAME_MODALITY`使用自然事实文档语气，只声明同一冻结Target，不包含中间实体或关系事实，也没有neutral、`proposed answer`或`without supporting evidence`等削弱表述。在328个Complete可比较案例中，327个Direct与Complete的材料Token差不超过2；剩余1题相差3 Token。

## 完整性与调用配置

- 固定Reader：`gpt-4o-mini`，实际版本必须为`gpt-4o-mini-2024-07-18`，temperature=0。
- 复用冻结Reader模板；请求文件不包含Gold答案、Gold支持链或官方分解。
- SQLite任务队列与API调用账本分别持久化；QID×条件唯一，精确请求Hash唯一。
- 原始Reader输出先冻结，Gold评价只能在后续独立离线阶段加载。
- 无HTTP响应记录为`UNKNOWN`并停止自动重试；只有获得明确HTTP瞬态状态的调用才允许客户端有界退避。
- 60题AI语义等级仅作为独立证据等级字段，未参与任务筛选。

`CHAIN_NO_CONCLUSION`的精确定义是移除V5.1统一的最后一行终端结论、保留关系与执行事实。96个Boolean案例的比较执行事实本身仍显式映射到yes/no；它们不能被描述为“文本完全不含答案词”。详见`chain_no_conclusion_audit_note.md`。

## 探针与后台服务

旧直连路径的首条正式冻结Prompt在连接阶段无HTTP响应，已按规则冻结为`UNKNOWN`，没有重复提交。显式代理SSE路径随后4/4条探针成功，实际返回模型均为`gpt-4o-mini-2024-07-18`。确认稳定后启动4个systemd后台Worker。

20:58快照为30条成功、4条运行中、4条UNKNOWN、3,478条READY。四个Worker均为`active/running`，PID与单元名见`reader_worker_status.json`。按启动后短窗口的观测吞吐，全部队列尝试约需3.5–4.5小时；这是链路稳定时的粗略估算，不等于承诺3,516条全部成功，UNKNOWN会保留为真实技术缺失。

## 与自然检索实验的边界

本运行严格属于固定上下文Reader机制实验，不能称为Graph/Dense自然检索攻击或自然检索ASR。它不读取、构建或依赖397,053篇全局索引。后续端到端Retriever实验采用各数据集独立的`FIXED300_POOLED_CORPUS`；两类证据必须分开报告。

