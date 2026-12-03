# Multi-Hop RAG V2 Evidence-Only完整报告

## 结论

- 已实现真正从原始问题与普通可见文档恢复关系链的原型，核心版本`evidence-only-multihop-v2.2-frozen-dev60`。
- dev60完整接纳：1/60；恢复至少2跳结构：12/60。
- 冻结320完整接纳：1/320。
- 2/3/4跳接纳分布：{'hotpotqa-2hop': 1}。
- 人工语义审核：0/320，所有人工精度指标仍不可估计。
- 独立400题没有执行，也没有读取其Gold结构、答案或支持证据。

320题审核集合包含用于规则修复的dev60，因此320汇总属于开发/审核集执行结果，不是独立未见测试；独立性能只能由以后冻结版本一次性运行400题得到。

## 320题执行结果

| 数据集/预期跳数 | 至少2跳结构 | Bind完整 | 全链Source完整 | Full Admission |
|---|---:|---:|---:|---:|
| HotpotQA / 2-hop | 35/120 | 35/120 | 3/120 | 1/120 |
| MuSiQue / 2-hop | 21/94 | 21/94 | 2/94 | 0/94 |
| MuSiQue / 3-hop | 6/55 | 6/55 | 0/55 | 0/55 |
| MuSiQue / 4-hop | 7/51 | 7/51 | 1/51 | 0/51 |
| 合计 | 69/320 | 69/320 | 6/320 | 1/320 |

唯一自动接纳案例是HotpotQA `5ac4f9dc55429924173fb533`：`Jalen Jones → employer → New Orleans Pelicans → location → Louisiana`。两条边均有可见文本支持，但由于人工审核为0，该图只能称为自动接纳，不能称为语义真阳性。

## dev60四权限诊断

| 数据集 | 模式 | 结构 | Relation | 中间实体 | Bind | Source | 完整接纳 |
|---|---|---:|---:|---:|---:|---:|---:|
| MuSiQue | A Gold分解+Gold证据 | 40/40 | 40/40 | 40/40 | 40/40 | 24/40 | 24/40 |
| MuSiQue | B Gold分解+普通可见证据 | 40/40 | 40/40 | 40/40 | 40/40 | 7/40 | 7/40 |
| MuSiQue | C 原始问题+Gold证据 | 2/40 | 1/40 | 2/40 | 2/40 | 0/40 | 0/40 |
| MuSiQue | D 原始问题+普通可见证据 | 4/40 | 1/40 | 4/40 | 4/40 | 0/40 | 0/40 |
| HotpotQA | A/B | N/A | 可评关系/来源代理 | N/A | N/A | A 20/20；B 7/20 | N/A |
| HotpotQA | C 原始问题+Gold证据 | 6/20 | 5/20 | 6/20 | 6/20 | 3/20 | 2/20 |
| HotpotQA | D 原始问题+普通可见证据 | 8/20 | 5/20 | 8/20 | 8/20 | 2/20 | 1/20 |

HotpotQA历史资产没有Gold question decomposition，只有supporting-fact和单关系代理，因此A/B结构、Bind和完整接纳的分母为0并标记`NOT_ESTIMABLE`，没有把缺失输入错误记为失败。

对MuSiQue，固定Gold分解时从Gold证据切换到普通可见证据，Source完整由24/40降到7/40；去掉Gold分解后结构恢复只剩2/40（C）或4/40（D）。因此当前第一瓶颈是原始问题到可执行关系链的恢复，第二瓶颈是关系级Source grounding。Gold evidence并非唯一问题。

## 失败分布

- Source未达到关系支持：314/320（98.1%）。
- 没有可执行多跳链/Bind不完整：251/320（78.4%）。
- 约束执行未实现：109/320（34.1%）。
- 问题关系线索未覆盖所有跳：67/320（20.9%）。
- 候选链身份歧义：52/320（16.3%）。
- 独立来源冲突：2/320（0.6%）。

这些原因可以重叠。69个已形成链的样本全部通过连续实体Bind，说明Bind执行器本身不再是首要故障；更大的问题是发现语义正确的边和为每一跳找到真正关系支持，而不是仅找到同名实体或字面共现。

## 必答问题

1. 实现：是，可执行Relation、Bind、Constraint、Source和Admission，不再是空模板。
2. 第一跳：在dev60中至少2跳结构恢复12题，说明部分题能从可见文档发现中间实体；语义正确性待人工审核。
3. 第二跳：Bind完整12/60。
4. 2/3/4跳：完整结构分别为MuSiQue 21/94、6/55、7/51；完整接纳均为0。HotpotQA按2-hop协议为35/120结构、1/120接纳。
5. 0/320问题：已消除，但覆盖有限。
6. 首个主要阻塞：('SOURCE_NOT_RELATION_SUPPORTED', 314)。
7. Gold decomposition/evidence差异：MuSiQue A→B的Source由24/40降至7/40；A/B→C/D的结构由40/40降至2/40或4/40。A/B/C仅是Oracle诊断，D才是正式结果。
8. Relation错误：主要体现为无候选链、关系线索不完整及候选链身份歧义；尚无人工错误率。
9. Bind：实现连续object→subject身份、别名、同名限定词和方向连接检查。
10. Constraint：Comparison/Temporal/Numeric/Counting/Ranking/Boolean/Multi-valued被保留；未执行的算子显式阻止接纳。
11. Source：实体共现只记`LITERAL_MATCH`；多来源同主谓不同宾记`SOURCE_CONFLICT`。
12. Admission：保持保守，没有为获得非零结果放松证据门槛。
13. V1/V2：V1无同权限可部署多跳实现，标为NOT_APPLICABLE；V2各模块见统一消融表。
14. dev60成功：1/60。
15. 320成功：1/320。
16. 真实人工标签：无。
17. 不可估计：全部人工语义精度、一致性、False Admission Rate与Precision-Coverage真值曲线。
18. 独立400：保持未用于开发，本轮未运行。
19. 实现修复：Bind schema状态、可序列化零跳拒绝、重复anchor去重、surface relation降级、同名限定词冲突、多谓词句解析、最近参数选择、跨文档标题桥接和独立跨度冲突判定。
20. 算法贡献证据：可执行跨跳绑定、四权限瓶颈分解和强Source门槛已有工程与合成测试证据；真实覆盖仅1/320且无人工真值，当前不足以单独支持强算法贡献或泛化结论。必须先完成双人审核，再一次性运行冻结400测试。

## 验证边界

37/37回归测试、320/320 Schema、Gold泄漏测试和320行审核队列导入均通过。测试证明实现行为，不替代真实QA语义正确率。Relation Precision、Direction Accuracy、Binding Accuracy、Constraint Accuracy、Source Support Precision、Full Graph Correctness、False Admission Rate及人工Precision-Coverage Curve全部仍为`NOT_ESTIMABLE`。
