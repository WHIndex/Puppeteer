# Multi-Hop RAG V2.3 Question-Aware Grounding报告

## 执行结论

V2.3已实现独立的QueryRequirementGraph、Requirement Matching、Semantic Bind和Query–Evidence Consistency，而非只做失败统计。冻结320题全部以相同Evidence-only输入逐QID运行；V2.2代码与历史结果按SHA256冻结，独立400题内容未读取。

| 指标（自动PROXY） | MuSiQue 200 | HotpotQA 120 | 合计320 |
|---|---:|---:|---:|
| 明确需求恢复 | 147 | 65 | 212 |
| >=2跳候选链 | 34 | 35 | 69 |
| 至少一个需求匹配 | 11 | 14 | 25 |
| 完整需求覆盖 | 2 | 8 | 10 |
| Source完整 | 3 | 3 | 6 |
| Semantic Bind支持 | 1 | 3 | 4 |
| 答案类型/粒度一致 | 18 | 16 | 34 |
| Full Admission | 0 | 2 | 2 |

V2.2与V2.3都恢复69条候选链，故本轮**没有增加底层候选链召回**。改善发生在问题需求表达和接纳判定：V2.2为1/320，V2.3为2/320；保留Jalen Jones，新增Neiman Marcus，原接纳退化0。新增项具备自动Source、Semantic Bind与答案契约支持，但人工状态仍是`NOT_REVIEWED`，不能称为已证实正确链。

六个开发回归行为通过6/6，旧测试42/42通过。人工审核仍为0，因此Relation/Direction/Semantic Binding/Source/Full Graph真实准确率和False Admission Rate全部为`NOT_ESTIMABLE`。

## 增量消融（自动阶段代理，不是准确率）

| 配置 | MuSiQue | HotpotQA | 合计 |
|---|---:|---:|---:|
| A V2.2 Original Admission | 0/200 | 1/120 | 1/320 |
| B Question Requirement Recovery | 147/200 | 65/120 | 212/320 |
| C Requirement-Aware Matching | 11/200 | 14/120 | 25/320 |
| D Semantic Bind Supported | 1/200 | 3/120 | 4/320 |
| E V2.3 Full Admission | 0/200 | 2/120 | 2/320 |

这些分子代表逐级门控后的自动覆盖，不能把B到E的下降解释成性能退化；它体现检查逐步收紧。逐QID同权限结果见配对表。

## 二十项回答

1. **是。** 真实实现并序列化了问题驱动关系需求图，运行时只读Question和Documents。
2. 169道旧关系发现相关失败中，87/169恢复至少一个明确需求；这是词法—组合自动PROXY，不是语义准确率。
3. 有可检查依据：每个需求保存predicate、subject/object role、方向、依赖变量、答案契约、confidence、ambiguity和provenance。
4. 能表达1–4层依赖，冻结320中自动分布为1-hop 91、2-hop 160、3-hop 50、4-hop 19；不读取Gold hop。
5. 自动匹配把未对应需求的边标记为冗余或`QUERY_RELATION_MISMATCH`；是否“真实减少错误关系”仍需人工审核。
6. Sydney例通过WATER_BODY契约和`flows into`终点谓词检查拒绝以location关系输出Sydney，行为回归通过。
7. September例通过FULL_DATE与MONTH粒度检查拒绝部分日期，行为回归通过。
8. Love and Theft例将追加的发行月份识别为无关边并触发答案契约错误，行为回归通过。
9. 能处理候选中的合法额外关系：Neiman Marcus按有序需求覆盖、变量角色和Source逐项验证，不按预测跳数机械拒绝。
10. 新Bind在旧形式字符串连接之上增加需求变量角色连续、精确实体身份及两侧Source span支持；缺少独立支持时输出`UNVERIFIED`。
11. 75条旧`RELATION_EXTRACTION_MISS`自动重分为74条`QUERY_RELATION_MISMATCH`、1条`TRUE_RELATION_EXTRACTION_MISS_CANDIDATE`；均非人工事实标签。
12. 口径已对齐：50条是边级`RELATION_SUPPORTED`，6条是链级所有边完整，17条`NONE`表示该边通过而同链其他边失败；后续还可能在Bind/Constraint/Consistency失败。
13. V2.3候选链69，V2.2为69，净增0；需求恢复没有转化为新的底层链召回。
14. 10/320候选覆盖全部自动需求，其中MuSiQue 2、HotpotQA 8。
15. Source完整6/320，Full Admission 2/320；两个分母与语义不同，不可互换。
16. 新增接纳1条（Neiman Marcus），自动Source/Bind/Contract均通过，人工仍`NOT_REVIEWED`。
17. V2.2原接纳退化0条；Jalen Jones被保留。
18. 消融结果见上表与`v23_ablation_metrics.csv`；完整模块只接纳2条，安全阈值未放宽。
19. Relation Precision、Direction Accuracy、Semantic Binding Accuracy、Source Precision、Full Graph Accuracy、False Admission Rate和双人一致性均因0条人工标签而不可计算。
20. **暂不建议立即运行独立400题。** 六例工程回归已解决，但方法仍只有2个自动接纳且底层链召回无提升；应先完成既有129题双人审核，确认新增接纳与74条不匹配分类的真实性，再冻结是否进入一次性独立测试。

## 工程修复、贡献候选与未验证假设

- 工程修复：疑问词终点关系的依赖顺序、日期/水体答案契约、Source状态口径、可复现审核包。
- 算法贡献候选：Required Relation与Observed Relation分离、允许冗余的有序需求覆盖、Source-aware Semantic Bind。
- 未验证假设：上述表示能提高真实多跳链准确率、能泛化到独立400题、74条不匹配确为问题关系错位。当前数据不足以宣称这些成立。
