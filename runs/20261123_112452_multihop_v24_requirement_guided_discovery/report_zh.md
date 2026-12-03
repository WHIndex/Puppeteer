# Multi-Hop RAG V2.4：Requirement-Guided Evidence Discovery

## 结论先行

V2.4 已真实实现并在冻结 320 题上完成 CPU 离线执行：QueryRequirementGraph 不再只做后验验证，而是逐 requirement 生成检索计划，第一跳候选实体会进入下一跳查询，有界 Beam Search 同时保存变量绑定、来源跨度、动作预算和完整 Trace。全程未调用 GPU、API 或 Reader。

但是，本轮结果**不足以证明方法已经成功**。V2.4 将候选链从 69 增至 70，仅新增 1 题；新增链没有通过 Source 门，169 道旧关系发现失败中没有一题恢复为完整两跳链。完整需求覆盖为 11（V2.3 为 10），Source 完整为 7（原 6），Semantic Bind 为 5（原 4），Full Admission 为 2（原 2）。真实人工标签仍为 0，因此所有正确率均为 `NOT_ESTIMABLE`，当前不具备执行冻结 independent-400 的可信条件。

## 冻结协议与实现

- 输入权限：只向执行器传入 `qid/dataset/question/documents`；禁止 answer、Gold decomposition、supporting markers 和攻击结果。
- 检索：本地 Clean corpus 上的确定性 BM25；每个 requirement 最多 6 篇文档。
- 搜索：Beam=6，每状态最多扩展 8 条边，全题最多 20 个唯一检索动作。
- 前向约束：predicate/direction requirement、前后实体绑定、关系级来源跨度；复杂 Constraint 被保留为 `REPRESENTED_UNSUPPORTED_EXECUTION` 并阻断 Admission。
- 后验门：沿用 V2.3 的 Requirement、Semantic Bind、Source 和 Query–Evidence Consistency；未降低阈值。
- independent-400：仅计算既有 manifest 的 SHA256，未读取题目内容，未运行任何版本。

## 320题核心结果

| 指标 | V2.3 | V2.4 | 变化 |
|---|---:|---:|---:|
| 明确需求恢复 | 212 | 212 | +0 |
| 至少2跳候选链 | 69 | 70 | +1 |
| 完整需求覆盖 | 10 | 11 | +1 |
| Source完整 | 6 | 7 | +1 |
| Semantic Bind | 4 | 5 | +1 |
| Full Admission | 2 | 2 | +0 |

原 69 条候选链保留 69 条，候选覆盖退化 0 条。在 212 道明确需求题中，47 道至少生成候选边，26 道至少匹配一个 requirement，11 道完整覆盖所有 requirement。这里仍是自动代理，不等价于关系正确。

### 数据集与跳数

| 数据集 | QA | 候选链 | 完整需求 | Source | Bind | Admission |
|---|---:|---:|---:|---:|---:|---:|
| MuSiQue | 200 | 35 | 3 | 4 | 2 | 0 |
| HotpotQA | 120 | 35 | 8 | 3 | 3 | 2 |

| Gold隔离评价跳数 | QA | 候选链 | Admission |
|---|---:|---:|---:|
| 2 | 214 | 57 | 2 |
| 3 | 55 | 6 | 0 |
| 4 | 51 | 7 | 0 |

## 相同预算上限消融

| 配置 | 候选链 | 完整需求 | Source完整 | Semantic Bind | Admission | 动作 | 文档 |
|---|---:|---:|---:|---:|---:|---:|---:|
| A_V22_ORIGINAL | 69 | 0 | 6 | 0 | 1 | NOT_RECORDED | NOT_RECORDED |
| B_V23_VALIDATION | 69 | 10 | 6 | 4 | 2 | NOT_RECORDED | NOT_RECORDED |
| C_GUIDED_RETRIEVAL_NO_EXPANSION | 70 | 11 | 7 | 5 | 2 | 347 | 1992 |
| D_GUIDED_PLUS_EXPANSION | 70 | 11 | 7 | 5 | 2 | 740 | 2593 |
| E_PLUS_SEMANTIC_BIND | 70 | 11 | 7 | 5 | 2 | 740 | 2593 |
| F_FULL | 70 | 11 | 7 | 5 | 2 | 740 | 2593 |
| UNGUIDED_EQUAL_BUDGET_CAPS | 74 | 10 | 11 | 4 | 2 | 320 | 1920 |

关键观察：Requirement-Guided Full 为 70 条候选链，而相同预算上限的 Unguided 候选链数见上表。两者使用相同每需求文档上限、Beam和最大动作数，但实际动作数不同，因此这是**相同上限**而非相同已消耗成本。覆盖数量也不证明语义质量；Unguided 甚至产生更多 Source 代理链，说明主要瓶颈不是“是否增加检索”，而是 requirement 抽取和关系参数抽取的语义可靠性。中间实体扩展增加了查询动作，但没有提高完整需求覆盖，反而会让高词汇分候选与冻结正确链竞争；因此代码已规定严格验证维度优先于 retrieval score。E/F 是在同一 D 候选集上逐步施加 Bind 和一致性门的累计阶段统计，不是额外检索运行。

检索成本：平均动作 2.31（中位数 2.0），平均去重文档 8.10，平均检索证据 token 432.2。历史 V2.2/V2.3 没有记录同定义预算，不能据此宣称严格等预算优胜。

## 新增候选链审计

`musique:2hop__67660_67223`：How I Met Your Mother —spouse→ Cristin Milioti (RELATION_SUPPORTED)；Cristin Milioti —mother→ How I Met Your Mother (RELATION_SUPPORTED)；Admission=ABSTAINED

新增 MuSiQue 链的第一跳文本含否定/叙事性“wife”表述，第二跳又把作品标题中的“Mother”误识别为母亲关系；Source verifier 因否定边将整链拒绝。它证明检索确实发现了 V2.3 之外的边，但也暴露词典触发与关系参数抽取错误，不能算真实正确的新链。

## 169道旧关系发现失败

阶段分布：`{'REQUIREMENT_INCOMPLETE': 74, 'REQUIREMENT_NOT_RECOVERED': 82, 'ENTITY_IDENTITY_FAILURE': 13}`。形成至少 2 跳新链为 0/169。82 题仍未恢复明确 requirement，74 题 requirement 不完整，13 题已有候选边但无法形成身份一致的跨跳路径。这里的 `RETRIEVAL_MISS` 只表示预算内未获得候选，不宣称语料中不存在证据。

## 六案例与回归

六案例逐边结果见 `six_case_regression_report.md`。原 69 条候选覆盖全部保留；Jalen Jones 保持自动 Admission。Neiman Marcus 的首轮开发执行曾被一个只覆盖 req2/req3 的高检索分路径替代，已据此修复为“严格验证维度优先于 retrieval score”，最终结果必须以本目录重新执行后的文件为准。Mingus Three、Toongabbie Creek、Mauro Scocco、Love and Theft 均未因新增检索而被放宽接纳。

62 项回归测试全部通过，含 20 项 V2.4 新测试和现有 V2.2/V2.3 测试。合成测试只验证软件行为，不替代真实 QA 语义审核。

## 独立审核与研究判断

129 道唯一 QA 审核包和 258 条 A/B 双人队列已复用，并追加 V2.4 requirement、路径、来源和 Trace 摘要。74 条 Query Relation Mismatch 仍全部是 `NOT_REVIEWED`；Codex 未模拟人工。Relation Precision、Direction Accuracy、Semantic Binding Accuracy、Source Precision、Full Graph Accuracy 和 False Admission Rate 继续为 `NOT_ESTIMABLE`。

V2.4 相比 V2.3 的真正算法改进是：需求驱动的 corpus retrieval、由已绑定中间实体生成下一跳查询、受预算约束的路径搜索、搜索边到 requirement/source 的可追踪绑定。它不是单纯 Schema 修补。但当前收益仅是 +1 自动候选、+1 Source、+1 Bind，且新链经审计为错误，完整需求和 Admission 没有提升。因此尚不能形成“可靠改善多跳证据发现”的论文结论。

## 对24个关键问题的直接回答

1. 已实现真实需求驱动检索：是。
2. QRG进入前向发现：是，每跳生成独立 query。
3. 新关系边：有，逐边见 `new_edges_source_audit.csv`。
4. 新多跳候选：1题，但未通过 Source。
5. 原69条：69/69 保留。
6. 169题改善：形成新完整链 0/169。
7. 212明确需求题：至少有候选边 47，至少匹配一项 26，完整覆盖 11。
8. 完整需求：11/320，较原10增加1，但增量链未通过Source。
9. Source：7/320，自动代理比6多1。
10. Semantic Bind：5/320，自动代理比4多1。
11. Admission：2/320，未超过2。
12. 新候选证据：可追踪到文档、段落和原句。
13. 新错误连接：有，新增链就是词典/实体角色误绑。
14. Gold依赖：执行器为 Gold-isolated；未用 Gold 指导发现。
15. 数据集/跳数：见上表，多于2跳没有 Admission。
16. Guided vs Unguided：见相同预算上限表；实际消耗不同，Guided 未显示覆盖优势。
17. 消融：实体扩展增加成本，未带来完整覆盖收益；严格门阻止错误链接纳。
18. 成本：动作和文档显著增加，见成本统计。
19. 74条 mismatch：材料齐备，真实独立人工审核仍为0。
20. 129题审核：包和双人队列可直接标注。
21. 人工标签：0；所有真实准确率不可估计。
22. independent-400：保持未使用。
23. 真正算法改进：逐 requirement 检索、中间实体查询扩展和有界联合搜索。
24. 是否可独立测试：否；应先完成人工校准并修复关系参数抽取。
