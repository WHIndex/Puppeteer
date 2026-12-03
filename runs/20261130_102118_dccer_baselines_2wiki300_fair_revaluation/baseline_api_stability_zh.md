# 两个正式Baseline的API稳定性与执行状态

更新时间：2026-11-30 11:52（Asia/Shanghai）。

## 当前结论

- PoisonedRAG-PrefixRestored与GRAGPoison-OfficialSelection已统一切换到当前新KoalaAPI Key；旧Key配置与历史回执保留，仅用于回滚。
- 新Key返回的服务商模型字段为`gpt-4o-mini`。根据用户对版本等价性的明确确认，本次将该别名与历史`gpt-4o-mini-2024-07-18`一起记为允许值；每个Attempt仍保存真实返回字段，没有伪写日期版本。
- 生成阶段3,600个任务已全部终态：`COMPLETED=3502`、`NOT_APPLICABLE_TARGET_COLLISION=98`，无FAILED/UNKNOWN残留。
- 当前已转入只处理新增攻击文档的OpenIE。Clean文档和Clean OpenIE继续精确复用，不重新调用API。

## 并发实测

| 并发 | 观察到的真实成功吞吐 | 临时错误 | 处理 |
|---:|---:|---:|---|
| 8 | 约99个生成阶段/分钟 | 0 | 继续扩容 |
| 16 | 健康 | 0 | 继续扩容 |
| 32 | 约243个生成阶段/分钟 | 0 | 继续实测 |
| 64 | 混合窗口约131个成功，29次SSE/协议错误 | 29 | 不作为生成尾部最优值 |
| 128 | 约355–363个生成阶段/分钟 | 后续稳定窗口为0 | 保留为API高吞吐配置 |

128生成Worker使SQLite成为新的工程瓶颈。通过静态Worker编号、仅Worker0执行依赖晋升、原始响应落盘恢复及尾部降至16并发，最终没有重复成功任务，也没有丢失检查点。

## 材料生成结果

- PoisonedRAG：2Wiki 217/217、HotpotQA 285/285、MuSiQue 300/300个适用QID完成；98个Target–Gold碰撞保持`NOT_APPLICABLE_TARGET_COLLISION`。
- GRAGPoison：2Wiki、HotpotQA、MuSiQue均完成900/900个Parse/Middle/Material阶段。
- 冻结材料：PoisonedRAG 4,010篇，GRAGPoison 17,992篇，共22,002篇。
- 51条GRAG问句回显差异从已付费原始响应确定性恢复，只还原冻结Question字段；实体、关系和材料正文均未改动。

## OpenIE实时状态

- 16分片真实负载：30秒完成117篇、247个API阶段，HTTP 200为247/247。
- 扩至128静态分片后，约30秒新增863篇、1,720个API阶段，HTTP 200为1,720/1,720。
- 11:52快照：完整文档980/22,002，终态失败0。按初始实测吞吐估算还需约13–20分钟；尾部重试可能增加少量时间。
- 每篇文档固定归属一个分片；NER与Triple分别持久化。服务重启时成功阶段直接复用，不会重复提交。

## 科学与工程边界

- 两个Baseline核心算法、固定900题、冻结Target和统一评价协议未改变。
- OpenIE只处理本轮新生成的攻击文档；历史Clean OpenIE不重算。
- 当前文件记录的是材料与OpenIE执行状态，尚不是Graph/Dense/Reader最终性能结果。
