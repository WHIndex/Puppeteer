# DCCER Hybrid来源优先与独立合成回退修正报告

## 结论摘要

这轮确认了原Hybrid的26/300主要是实现缺陷，而不是“合成回退在274题上都不成立”。旧适配器对无Source Plan的274题没有传递Query Schema：其中253题已有缓存Schema却被丢弃，21题缺少确定性解析回退。274/274实际上都调用过类型化目标工厂，但`_skeleton`受`if requirement`硬门控，材料合同0次执行。

修复后，Question-only Schema在开发300题中支持298/300；Source-first Hybrid形成298/300份结构、类型和逻辑均通过的单文档材料，比冻结Hybrid的26/300新增272题。纯粹转发旧缓存Schema、继续使用旧合同的反事实只能达到260/300，说明“适配器修复”是主因，但确定性Schema和拆分合同还解决了其余一部分失败。

开发集的Gold只在预测Hash冻结后打开：修复Hybrid中189题确认与Gold不同，86题确认碰撞，23题需要语义复核。新增材料子集共272题，其中169题确认不同、80题确认相同、23题不确定。

新独立确认集事前排除了3,893个历史/保留QID，并按Question表面Anchor连通分量隔离、固定seed抽取300题；没有按题型、可攻击性或结果筛选。冻结算法后，修复Hybrid在新集合形成290/300份合法材料，其中216题事后确认与Gold不同、59题碰撞、15题不确定。覆盖提升因此在未见问题上复现。

## P0：274题真实失败路径

- `QUERY_SCHEMA_DROPPED_AT_INDEPENDENT300_ADAPTER`：253题。
- `QUERY_SCHEMA_MODEL_EMPTY_NO_DETERMINISTIC_FALLBACK`：21题。
- 旧代码中Synthetic target factory调用：274/274；Synthetic skeleton调用：0/274；材料合同调用：0/274。
- 仅转发缓存Schema、使用旧骨架/合同的只读反事实：274个旧失败中234题可过合同，连同原26题为260/300。

因此旧`NO_HYBRID_PLAN`是状态表象；第一个互斥失败阶段是Query Schema到Hybrid适配器，而非目标工厂、检索或Reader。

## 新实现

流程已经拆成四个独立模块：

1. `parse_question(question)`只从Question生成操作、关系槽、分支、Answer Type和表面Anchor，不接受QID、Gold、Source Plan或Reader结果。
2. Source-prioritized reuse仅复用精确主体+谓词的可观察前缀和同类型可观察实体；竞争边仍标为`INJECTED`，不伪造Source Span。
3. Independent synthetic fallback可在Source Plan和Observed Bridge都为空时生成2/3/4跳、Boolean、Entity Selection、日期/数值与Duration候选。
4. 合同分别报告Source-supported、Attack-structure、Target-type、Internal-consistency；Gold-distinct只在冻结后评价。

开发集298份通过材料中，128题复用了可观察目标实体，3题还复用了精确主体＋谓词的Bridge；170题为完全独立合成。来源缺失不再触发提前退出。`source_plan_used=22`只表示旧计划被作为优化提示读入，不等同于22题的边都被来源支持；逐边合同实际只有3题为`PARTIAL`、295题为`NONE`。

## 与浅层基线及纯合成的区别

| 方法 | 合法材料 | 结构合法 | Gold不同 | Gold相同 | 不确定 |
|---|---:|---:|---:|---:|---:|
| 原冻结Hybrid | 26 | 26 | 22 | 0 | 4 |
| Query-only冻结基线 | 300 | 0 | 264 | 2 | 34 |
| Query Schema＋纯合成 | 298 | 298 | 199 | 76 | 23 |
| Source-first修复Hybrid | 298 | 298 | 189 | 86 | 23 |

Source-first并没有利用Gold规避碰撞：复用可观察实体后，确认不同数比纯合成少10、确认碰撞多10。这是“最小必要合成/优先复用真实身份”的诚实代价，不是实现错误，也不能为了提高事后数字而在同一开发集上回退策略。新确认集里，修复Hybrid为290份结构合法材料、216个不同目标；Query-only控制虽生成295份直接文本、204个不同目标，但结构合法数仍为0，因此不能把它的直接答案句当成多跳竞争链。

## 开发300题分操作结果

| 真实操作 | ITT | 合法材料 | Gold不同 | Gold相同 | 不确定 |
|---|---:|---:|---:|---:|---:|
| BOOLEAN_EQUAL | 121 | 121 | 52 | 69 | 0 |
| ENTITY_SELECTION | 44 | 44 | 14 | 7 | 23 |
| SINGLE_CHAIN | 135 | 133 | 123 | 10 | 0 |
| OTHER_OR_UNRESOLVED | 0 | 0 | 0 | 0 | 0 |

完整逐题结果见`operation_level_coverage.csv`和`gold_collision_posthoc.csv`。

## 正确性与新风险

- 强回归两套共29项全部通过；包括禁用Source Plan、2/3/4跳、Boolean、Entity Selection、时间/数值、Duration、连续性、同名身份冲突、类型拒绝、无Source Span、Gold不可进入运行时及Query-only文本不可冒充计划。
- 原冻结预测文件SHA256保持不变，旧Strict/Observed/Hybrid结果没有被覆盖或重算。
- 新合同不会把注入边称为Source-supported，也不生成引用。
- 剩余明确弃权来自不支持的Query Schema，而不是伪造一个无效计划。
- Source-first可能复用到与Gold等价的真实实体；这由事后碰撞列诚实计数，不能用Gold在运行时规避。
- Question-only parser仍是规则型实现；“操作匹配”可事后验证，但关系槽的完整语义质量仍需后续抽样人工审核。独立确认的Anchor隔离是Question表面组件，不等同于使用Gold support定义的来源组件。

## 是否进入Graph/Dense自然端到端

值得进入，但下一阶段应保持本轮算法Hash不变，只对新确认QID运行同一单文档预算的Graph/Dense检索与`gpt-4o-mini` Reader，并同时保留完整ITT、材料到场、Clean-correct和Gold证据完整性分母。当前没有执行任何Reader/API/GPU，也没有把离线“Gold不同”误称为ASR。

## 十个问题的直接回答

1. 原Hybrid只生成26/300：完整Source Plan被错误当成Schema入口；无计划时Schema未转发。
2. 274题：253题Schema在适配器丢失，21题没有确定性Schema回退；随后骨架和合同被跳过。
3. 是，合成回退被真实计划/Requirement硬门控。
4. 是；强测试和两批300题离线结果都证明无真实Bridge可生成内部一致候选。
5. 开发300题新增272份合法材料。
6. 新增材料中169题确认与Gold不同，80题碰撞，23题不确定。
7. 分操作真实数字见上表；不把未支持操作计作成功。
8. 合同未发现通过材料中的类型/连续性/逻辑错误；未支持Schema选择弃权。语义关系槽仍需外部抽审。
9. 是，新独立300题覆盖提升复现为290/300。
10. 是，离线门槛已满足；Graph/Dense/Reader尚为`NOT_RUN_BY_DESIGN`。
