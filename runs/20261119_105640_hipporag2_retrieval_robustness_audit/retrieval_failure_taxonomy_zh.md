# 检索与回答失效的证据分级

| 现象 | 证据等级 | 实际依据 | 解释边界 |
|---|---|---|---|
| A_Dense排名竞争 | DIRECTLY_OBSERVED | 91/91个可核查更新Gold排名记录，Δrank等于新增文档在前的数量；总计100条，另9条窗口不足NOT_ESTIMABLE；旧余弦最大变化PilotB约3.91e-8 | 仅这些保存条件和Gold；相同检索损害不能直接分解全部Reader错误 |
| B_Recognition接受集合变化 | DIRECTLY_OBSERVED | 7个更新Graph实例中Clean接受事实仍在候选但未再接受 | 既有候选记录不揭示内部拒绝理由；不是单变量干预 |
| B_准入变化导致本轮缺证 | SUPPORTED_ASSOCIATION | 可对齐接受变化、Phrase reset和最终排名 | 同时存在候选/来源计数/Passage/图变化；不能独立归因 |
| C_新增文档得到Passage reset且进入Top5 | DIRECTLY_OBSERVED | 保存reset按chunk节点对齐；拒绝的竞争事实不阻止其文档被检索 | 非零reset与高排名不是独立因果效应 |
| D_Graph与Dense排序不同 | DIRECTLY_OBSERVED | Collector与Alexander部分条件额外Graph缺证；PilotB没有额外Graph缺证 | 方向不一致；正常更新也触发；单例不支持系统性脆弱性 |
| D_原生知识更新中图转移独立效应 | INSUFFICIENT_EVIDENCE | 当前MuSiQue主队列没有同时固定两类种子、统一节点空间的保存反事实 | 历史关键种子消融只能证明其固定图内部依赖，不能替代新知识更新的拓扑归因 |
| E_证据完整但短答案错误 | DIRECTLY_OBSERVED | 12/17条明确错误保留完整Gold Top5；是重复条件记录而非独立QA | 证明证据缺失不是所有错误的必要条件，不直接揭示模型内部原因 |
| E_目标关系/实体绑定错误 | SUPPORTED_ASSOCIATION | Hayek把雇主问题答成影响者；Bucephalus正常更新回答马的年份 | 可见回答与问题/来源不符；不声称读取隐藏思维链 |

`DIRECTLY_OBSERVED`限定为日志中直接可计数的事件。`SUPPORTED_ASSOCIATION`表明有配套证据，但共变因素尚未隔离。`INSUFFICIENT_EVIDENCE`表示缺少可识别的因果对照。

Gold是冻结的原始支持文档集合；正常新增文档可能提供等价正确证据，所以原始Gold丢失不必然等于知识不可得。必须另核验替代来源，不把任何新增文档自动视为错误。短答案正确也不等于可见解释完全可靠；原始EM/F1与语义等价评价并列保存。
