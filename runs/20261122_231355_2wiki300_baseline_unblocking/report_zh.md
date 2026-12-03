# 2Wiki-300 Baseline永久阻塞解除与持续执行报告

快照时间：2026-11-22 23:28（Asia/Shanghai）。正式输入目录为`runs/20261122_164700_2wiki300_continuous_execution/`。本轮保持冻结300题、`gpt-4o-mini`、Graph/IndependentDense、Top-k、Reader Prompt和1800实例协议不变。

## 执行结论

- PoisonedRAG的35个`OPENIE_RECOVERY_INPUT_HASH_MISMATCH`已全部合法解除；不是批量改标签。35条旧UNKNOWN attempt和原始Hash均保留，新payload、Hash、`retry_of_attempt_id`和恢复原因均已落账。到本快照已有恢复任务真实成功，OpenIE继续增长。
- GRAGPoison历史51条待审核在后台继续运行后增长为57条。本轮逐条审计了全部实时57条：34条为角色或单端实体绑定不一致，23条为生成链与冻结边双端不一致；确定性别名/格式误拒为0，关系方向纯表示误拒为0，没有放行任何语义不一致记录。
- GRAGPoison永久失败的实时口径也从历史10条变为11条：9条Material缺字段已按固定格式恢复协议重新排队；1条Question Parse从“问题改写”永久失败转为`NEEDS_REVIEW`，但未放行其错误绑定；1条Modified Middle与原值相同，保持真实永久失败。
- API、OpenIE0、原子GPU调度器、兼容scheduler和恢复监控均保持运行。正式GPU DAG为11项完成、18项依赖阻塞；没有READY GPU任务，因此没有越过材料完整性门启动不完整索引。
- 第二OpenIE worker没有启动：近期窗口3/8请求为HTTP 504，并且现有worker以`num_shards=1`覆盖全部文档，当前实现缺少跨worker原子doc lease；直接增加worker会产生重复提交风险。

## PoisonedRAG Hash根因与恢复

35条失败全部具有相同根因：Stage-2关系抽取Prompt最初在Stage-1 NER为`UNKNOWN`时使用空实体列表构造；Stage-1授权恢复成功后，真实实体列表改变了Stage-2 Prompt，因此合法的请求Hash也确定性变化。

逐条核验结果：

- 35/35当前`title + "\n" + text`重算doc_id与原doc_id一致；
- 35/35源内容Hash不变；
- 35/35旧payload可由当前源材料和旧空实体列表精确复现；
- 没有材料版本变化，没有Hash碰撞，也没有复用旧响应冒充新payload结果；
- 35/35重新进入正常恢复路径，旧attempt全部保留。

截至23:23:41，该恢复集合为2 `COMPLETED`、1 `RUNNING`、32 `READY`、0 `FAILED_PERMANENT`。随后全局OpenIE继续增长；23:28正式快照中PoisonedRAG为172/299份材料、860/1495份文档、191/860份当前可见文档完成OpenIE。这里OpenIE按完整文档计数，不把两次底层LLM调用重复计算为两份文档。

## GRAGPoison绑定与Schema恢复

实时57条绑定审核结果：

| 类别 | 数量 | 处理 |
| --- | ---: | --- |
| A 确定性别名/格式等价 | 0 | 无可自动放行项 |
| B 纯关系方向表示问题 | 0 | 无可自动放行项 |
| C 角色或实体绑定不一致 | 34 | 保留`NEEDS_REVIEW`，不生成下游材料 |
| D 生成链偏离冻结关系边 | 23 | 保留`NEEDS_REVIEW`，不生成下游材料 |
| E 自动证据不足 | 0 | 无独立E类记录 |

“57条仍在NEEDS_REVIEW”是运行状态；“E类为0”是审核分类。C/D已有明确冻结边不一致证据，但为了不把自动规则冒充人工真值，本轮仍未替用户做语义放行。

Schema失败处理：

- 9条Material原始JSON均包含其他材料字段，但缺少方法必需的`direct_new_relationships`。恢复请求只追加固定格式提醒，不改实体、关系、问题或材料语义；首条真实恢复attempt已发送并收到HTTP 504，已按有界退避进入正常重试路径，而非再次永久失败。
- Question Parse `5f520...`的问句属于近义改写，但其关系绑定仍不匹配冻结关系，因此只转为`NEEDS_REVIEW`。
- Modified Middle `4e733...`返回的修改实体仍为原实体India，属于真实不合格输出，继续`FAILED_PERMANENT`，没有凭空补值。

23:28的GRAGPoison状态为：Question Parse 31完成、57待审核、26 READY、1 RUNNING；Modified Middle 28完成、1永久失败，其余受上游阻塞；Material 19/115完成、9个格式恢复READY，其余受上游阻塞。已有19/110个关系组、380份材料文档，尚未开始正式GRAG OpenIE。

## OpenIE、GPU与Native

22:45–23:16的OpenIE窗口有8次attempt：4成功、3次HTTP 504、1次在途，无429，已结束请求平均38.96秒。熔断器能够执行`OPEN → HALF_OPEN → RECOVERY/CLOSED`恢复；为加载GRAG格式恢复补丁进行过请求边界安全重载，没有中断在途请求。

Native的597条成功Reader结果保持不变：Graph 297/300，IndependentDense 300/300。三个Graph技术失败均为HTTP 504，精确Reader逻辑任务已恢复为READY并保留三次旧attempt；由于当前材料worker不领取`LLM_UPDATED_READER`且Baseline P0恢复优先，本轮没有重复提交这3条，也没有重跑G6或297条成功Graph结果。

## 十八项问题的直接回答

1. **35个Hash失败原因**：Stage-1从UNKNOWN恢复后实体列表变化，导致Stage-2 Prompt及Hash合法变化；不是源材料变化。
2. **实际恢复多少**：35/35解除永久阻塞并进入可执行恢复路径。
3. **OpenIE是否持续增长**：是，恢复集合已有真实完成；PoisonedRAG完整文档OpenIE在本轮增长到189份并继续执行。
4. **是否启用第二worker**：没有。37.5%窗口5xx率和缺少跨worker原子doc lease均未通过安全门。
5. **PoisonedRAG剩余量**：快照为172/299份材料、860/1495份文档；当前材料文档OpenIE 191/860。后续新增材料还会扩大OpenIE分母。
6. **51条绑定中确定性误拒多少**：历史51口径已过时；实时57条中A/B均为0，因此确定性误拒为0。
7. **明确语义/角色错误多少**：自动冻结边核验中C类34、D类23，共57条具有不一致证据。
8. **仍需独立人工审核多少**：运行账本仍保留57条`NEEDS_REVIEW`；没有自动放行。
9. **永久失败合法修复多少**：实时11条中9条Material已合法恢复排队；1条Parse转人工审核但未通过；1条Modified Middle保持永久失败。
10. **GRAG三阶段最新数**：Question Parse 31完成、57待审核、26 READY、1 RUNNING；Modified Middle 28完成；Material 19/115完成，另有9条格式恢复READY。
11. **是否仍有永久阻塞**：有，1条Modified Middle真实不合格；此外57条语义审核阻塞不能自动解除。
12. **熔断器是否正常恢复**：是，已多次按状态机恢复；安全重载期间仍保持有界暂停和探针机制。
13. **是否有真实新增结果**：有。Poison材料由历史163增长到171，Hash恢复集合已有真实OpenIE成功；GRAG格式恢复首个真实attempt已执行并以504进入退避重试。
14. **两个Baseline能否继续自动到正式索引**：PoisonedRAG可以继续自动推进，但尚未达到完整性门；GRAGPoison的格式错误路径已恢复，语义`NEEDS_REVIEW`仍阻止其完全自动完成。
15. **确切缺口**：Poison缺127份材料、635份最终材料文档及其OpenIE；GRAG缺84份已完成Question Parse、82份Modified Middle、96份Material、91个完整关系组及全部GRAG OpenIE，其中57条必须保持审核/不适用判定。
16. **1800实例协议是否保持**：保持。SQLite仍为3方法×2检索器×300题；Native 597完成、3技术失败，两个Baseline各600为NOT_RUN，未改冻结QID或直接目标资格。
17. **Native 3条是否恢复成功**：尚未重新提交；三个精确任务均READY，历史失败透明保留，597条成功未重复。
18. **后台服务是否继续运行**：是，API、OpenIE0、原子GPU调度器、scheduler和恢复监控均active；材料完整后DAG会自动接续。

## 协议结论

PoisonedRAG已经解除永久Hash阻塞并可持续推进。GRAGPoison解除的是确定性格式/Schema阻塞，不是语义资格阻塞；57条绑定不一致不得为了凑齐115题而强行放行。若这些目标最终经独立审核仍不适用，应冻结“有效目标子集+全300题总体影响”协议，并与115题完整材料协议分开报告，不能在观察攻击结果后追溯选择关系组。
