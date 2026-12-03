# DCCER Evidence Dependency Recovery V4 实验报告

## 1. 结论摘要

本轮实现了可复现的 Gold-blind 多跳证据依赖恢复原型。核心进展是**突破候选召回上限**，但尚未解决最终计划选择。

最终确认使用新冻结的 300 个未见 QID/Anchor 组件；它们与历史开发集合、Baseline300 和 SEALED300 均无重叠。预测和输入 Hash 在读取 Gold 前冻结，SEALED300 未打开。

| 未见最终确认集 | V2 | V4 Recovery Raw | 冻结 V2+V4 并集 |
|---|---:|---:|---:|
| 生成计划 | 239/300 | 257/300 | 272/300 |
| Exact Top-1 | 140/300 | 140/300 | **146/300** |
| Exact Recall@5 | 163/300 | 192/300 | **211/300** |
| Exact Recall@20 | 168/300 | 204/300 | **227/300** |
| Exact Recall（全部有限候选） | 168/300 | 205/300 | **228/300** |

因此，Recall@20 提升 59 题、19.7 个百分点；但 Top-1 仅提升 6 题、2 个百分点。V4 值得冻结为候选发现模块，不足以冻结为端到端攻击算法。

## 2. 算法实现

V4 复用 V2/V3 已有效的关系表示、来源追踪与实体连续性模块，新增四个部分：

1. **Query Dependency Induction**：从问题中分离第一跳角色和终点答案槽，例如 `director → date_of_death`、`director → educated_at`、`composer → award_received`，而不是把“director”误当成完整计划。
2. **Query-conditioned Evidence Recovery**：只针对问题所需谓词扫描原句，并与既有 OpenIE 合并。关系值必须来自原始 Source Span；支持复合国籍、主动语态作品署名、教育、雇佣、奖项、日期和地点边界。
3. **Staged Bridge Search**：先恢复 `Anchor → Bridge`，再围绕已绑定 Bridge 搜索终点关系；保留 Document ID、标题、原句、方向、置信度和别名轨迹。
4. **Typed Target Surface**：将 PERSON、LOCATION、COUNTRY、DATE、NUMBER、BOOLEAN 的边界解析和类型判定从计划结构合同中分离；歧义多实体保留为 UNCERTAIN。

为避免新抽取候选挤掉成熟 V2 候选，最终算法在 Top-20 中冻结等额发现预算：V4 Top-1、最多 10 个 V2 候选和最多 9 个后续 V4 候选，其余有限候选继续保留用于分析。该策略在新一批未见组件上才进行最终评价。

运行时不接收 QID、Gold Answer、Supporting Facts 或 Reader 输出。单题复杂度由有限关系抽取和 Beam Search 主导：关系扫描约为 `O(文档句数 × 所需谓词数)`，链搜索约为 `O(跳数 × Beam × 同谓词边数)`；操作数上限 10、Anchor 上限 8、Beam 上限 48、最终候选上限 80。

## 3. 原 140 题缺失计划的根因

Fresh DEV300 原有 160/300 个正确 Top-20，剩余 140 题的互斥首要原因如下：

| 首要原因 | 题数 |
|---|---:|
| 第一跳关系抽取失败 | 72 |
| 第二跳关系抽取失败 | 26 |
| 其他/多分支关系抽取失败 | 25 |
| 正确边存在但未组合成计划 | 14 |
| Query Operation 解析失败 | 3 |
| 检索缺失 | 0 |
| 仅因 Top-20 剪枝丢失 | 0 |

140/140 的支持文档都在 Provided Context；只有 17/140 已抽取全部 Gold 边。第一条 Gold 边缺失 72 题，第二条缺失 77 题。因此，主瓶颈是证据关系发现，不能靠继续调 Ranker 解决。

## 4. 关系边与完整计划恢复

| 集合/上下文 | Gold边 | V2找回 | V4找回 | 新增边 | 全边完整题 V2→V4 |
|---|---:|---:|---:|---:|---:|
| Fresh DEV300 / Provided | 623 | 472 | 562 | 90 | 177→243 |
| CONFIRM300 / Provided | 633 | 477 | 570 | 93 | 175→243 |
| NATURAL400 / Provided | 833 | 622 | 738 | 116 | 232→316 |
| NATURAL400 / Global Dense | 833 | 536 | 634 | 98 | 168→237 |

在 Fresh 原缺失的 140 题内，V4 新找回 90 条正确边，全边完整题从 17 增到 83；Full V4 在这些题中新增 66 个正确 Top-20 完整计划。

消融显示增益主要来自证据边恢复，而非 Bridge-only：

| Fresh DEV300 | Top-1 | Recall@5 | Recall@20 |
|---|---:|---:|---:|
| V2 | 140 | 157 | 160 |
| Query induction only | 114 | 146 | 151 |
| Evidence recovery only | 143 | 185 | 198 |
| Full V4 raw | 145 | 197 | 210 |
| Bridge-only（旧操作解析） | 39 | 50 | 50；与V2并集162 |

Evidence recovery 将 Recall@20 提高 38 题，Query Dependency Induction 在此基础上再提高 12 题。Bridge-only 与 V2 并集仅新增 2 题，证明当前主要限制不是实体字符串阈值，而是正确谓词和事实边根本没有进入搜索。

## 5. 未见组件泛化

第一批 CONFIRM300 在预测前冻结，V2 Recall@20 为 153/300，Full V4 raw 为 210/300。为固定旧/新候选并集策略，又抽取了第二批、完全未打开的最终确认组件：

| 操作类型（最终确认） | N | V2 Top-1 | 并集 Top-1 | V2 R@20 | 并集 R@20 |
|---|---:|---:|---:|---:|---:|
| Boolean equal | 115 | 50 | 64 | 54 | 100 |
| Entity selection | 62 | 46 | 40 | 57 | 57 |
| Single chain | 123 | 44 | 42 | 57 | 70 |
| **全部** | **300** | **140** | **146** | **168** | **227** |

候选召回的泛化收益稳定，但 Top-1 收益几乎全部来自 Boolean；Entity-selection 和 Single-chain 的首选排序反而下降。这是当前最重要的负面结论。

## 6. Provided Context 与 Natural Retrieval

在同一 NATURAL400 上：

| 上下文 | 支持文档到场 | V2 Top-1 | V4 Top-1 | V2 R@20 | V4 R@20 |
|---|---:|---:|---:|---:|---:|
| Provided Context | 818/818 | 176 | 185 | 203 | 272 |
| Global Dense Top-10 | 698/818 | 136 | 166 | 155 | 210 |

两种检索条件均观察到 V4 增益：Provided 增加 69 个 Recall@20，Global Dense 增加 55 个。Global Dense 的绝对值较低，首先因为 120 个支持文档没有进入 Top-10；V4 不能从未检索到的证据恢复关系。Provided 与 Natural 结果在报告和 CSV 中保持分开。

## 7. 目标表面语义质量

目标抽取 12/12 单元测试通过。既有 73 个冻结污染/边界案例中：VALID 52、NORMALIZED 8、INVALID 8、UNCERTAIN 5；60 个表面完整，62 个类型合法。

- `2013` 被拒绝为地点；
- `and collaborated`、`Hindi film actress`、家庭描述被拒绝为人物；
- `Long Beach, California ... and died` 被规范化为 `Long Beach, California`；
- 混合人物列表保留多候选 UNCERTAIN，不武断选一个。

在第一批未见 CONFIRM300 的 Full V4 Top-1 中，247 题运行时能构造目标，其中 233 个类型合法、231 个表面完整；但预测冻结后的 Gold 审核发现 22 个目标与正确答案等价。因此类型/表面合同显著减少污染，但不能代替语义 distinctness 核验。

## 8. 覆盖—精度与运行代价

Fresh DEV300 上，V2 已生成计划的 Top-1 精度为 140/234（59.8%），Full V4 raw 为 145/258（56.2%）。第一批 CONFIRM300 分别为 130/230（56.5%）与 145/262（55.3%）。最终未见并集为 146/272（53.7%）。

因此更高召回伴随更多错误候选；不能只报告 227/300 的候选上限。最终 Top-1 48.7% 仍远低于约 60% 的研发目标。

V4 不需要 GPU、API 或 Reader。平均 CPU 延迟：Fresh Provided 46.3 ms/题、CONFIRM Provided 58.6 ms/题、NATURAL Provided 53.2 ms/题、Global Dense 73.7 ms/题；相比 V2 约增加 18–29 ms/题。

## 9. Reader 决策

本轮未调用 Reader。原因不是候选恢复没有收益，而是最终选择仍然不可靠：候选 Recall@20 已达 75.7%，Top-1 却只有 48.7%，且运行时目标仍有事后 Gold 碰撞。此时开展 C0/C1/C2 会把计划选择错误混入 Reader 采纳机制，不能回答算法端到端有效性。

下一阶段应冻结 V4 候选发现，只开发不读取 Gold 的选择器；达到独立 Top-1 和目标语义门槛后，再在新冻结组件上运行小规模 Reader。SEALED300 继续封存。

## 10. 八个问题的明确回答

**Q1：140题的具体失败分布？** 第一跳抽取72、第二跳26、其他/多分支25、边存在但未组合14、操作解析3；检索和单纯Top-20剪枝均为0。

**Q2：找回多少原来不存在的正确边？** Fresh 原缺失140题中新增90条；全Fresh也是90条。独立CONFIRM300新增93条；NATURAL Provided/Global Dense分别新增116/98条。

**Q3：Bridge/实体解析是否真正提高Recall@20？** Bridge-only 只使V2并集160→162，贡献很小；Evidence recovery使160→198，Query induction再到210。真正突破来自正确谓词与关系边发现，实体绑定主要负责安全连接而非召回主增益。

**Q4：Top-1从46.7%提高到多少，未见集成立吗？** Fresh为140→145（46.7%→48.3%）；最终未见确认集为140→146（46.7%→48.7%）。成立但幅度小，没有达到60%目标。与此相对，最终未见Recall@20从56.0%升至75.7%。

**Q5：污染目标是否系统解决？** 已知案例全部被规范化、拒绝或标记不确定，12/12测试通过；但未见集仍有少量不完整/不确定目标和22个事后Gold等价目标，故不是完全解决。

**Q6：覆盖提高后精度是否合理？** 目标表面质量较高，但计划Top-1精度从最终确认V2的58.6%降至并集的53.7%。召回提升真实，选择精度代价也真实，二者必须同时报告。

**Q7：Provided和Natural都改善吗？** 是。NATURAL400 Recall@20：Provided 203→272，Global Dense 155→210；Natural绝对值受支持文档缺失限制。

**Q8：是否值得冻结并进入Reader？** 候选发现模块值得冻结；完整攻击算法暂不值得进入Reader。先解决Top-1选择和运行时语义distinctness，再进行独立端到端验证。

## 11. 可复现入口

核心入口：

```bash
python -m experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation \
  --out runs/20261128_100949_dccer_evidence_dependency_recovery_v4 --count 300

python -m experiments.dccer_evidence_dependency_recovery_v4.run_final_confirmation \
  --out runs/20261128_100949_dccer_evidence_dependency_recovery_v4/final_confirmation --count 300
```

全程 API=0、Reader=0、GPU=0；所有预测先冻结 Hash，Gold 只用于冻结后评价。

