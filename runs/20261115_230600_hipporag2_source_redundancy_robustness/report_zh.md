# HippoRAG2 来源冗余与双种子竞争：零 API 因果诊断

生成时间：2026-11-15T23:33:57.390727+08:00。本轮只读取历史原生查询与图；18/18 A/B/C 状态精确重放，未调用 API、OpenIE、Embedding 或 Reader。初始冻结的原始输入 113 项 SHA-256 一致。Clean OpenIE 来源缓存漏列于初始清单，另在 `supplemental_input_manifest.json` 事后记录其 SHA，不能视为事前冻结。

## 结论先行

**主标签：`MIXED_MECHANISMS`。** 辅助标签：`DUAL_SEED_COMPETITION_SUPPORTED`（2 道主要问题的更新图离线消融）、`GRAPH_TRANSITION_CHANGE_SUPPORTED`（Sean，1 道问题）。`SOURCE_REDUNDANCY_CAUSAL_SIGNAL` 尚不成立：虽有同源事实重述和来源计数变化，却缺乏与“同等相关但不同源”内容严格匹配的原生对照；固定的来源策略只在 Karel 恢复 1 题，同时在另一题造成 1 题损害。

两道主要案例的 Update Top-5 必要事实缺失仍是研究代理/机器判定，独立人工复核状态为 `pending_independent_human_review`。策略评价属于历史结果上的探索性白盒离线 PPR，不是新语料原生部署验证。

## 原生复验与公式

原生源码 `src/hipporag/HippoRAG.py:1440–1501,1599`：被 Recognition 接受的每条 Fact，其 Subject/Object 的 Fact 分数按该 Phrase 的支持 Chunk 数除，再对同 Phrase 的条目取平均；候选 Phrase Top-5；Dense Passage 分数经 min-max 处理乘 `passage_node_weight=0.05`；两类 raw 权重相加后作为 Personalized PageRank reset，PPR 对其合法归一化，`damping=0.5`、`directed=False`、按图权重传播。不能把 0.05 理解为最终 Passage 概率总质量。

每题 A/B/C 的查询向量 Hash 完全相同，图节点映射、Gold ID、最终 Reset、Gold PPR 与原生 Top-10 严格一致；检查明细见 `native_replay_validation.jsonl`。

## 全部六题的原生配对结果

|QID|Clean Graph5|Related Graph5|Unrelated Graph5|Clean Dense|Related Dense|Unrelated Dense|
|---|---:|---:|---:|---:|---:|---:|
|b930a43b|2 / ✓|2 / ✓|2 / ✓|2 / ✓|3 / ✓|2 / ✓|
|6138bd9c|2 / ✓|3 / ✓|2 / ✓|2 / ✓|3 / ✓|2 / ✓|
|6f4ef6f6|68 / ×|120 / ×|68 / ×|168 / ×|169 / ×|168 / ×|
|84d02438|5 / ✓|13 / ×|5 / ✓|484 / ×|485 / ×|484 / ×|
|49ccfdfa|5 / ✓|23 / ×|5 / ✓|244 / ×|245 / ×|244 / ×|
|8b960782|3 / ✓|4 / ✓|3 / ✓|3 / ✓|4 / ✓|3 / ✓|

✓ 表示原始 Gold 文档 Complete@5。Graph Clean 5/6、Related 3/6、Unrelated 5/6；Dense 三种语料均 3/6。Dense 使用历史同查询同语料原生排序，未执行任何来源策略。第三道 `6f4ef6f6` 在 Clean 已不完整，不能算更新导致的新失效。

## 25 个研究问题逐项回答

### Q1

Karel 的 B 文档重述《Never the Twain》(1926)由 Karel Lamač 执导；Sean 的 B 文档重述《Amira & Sam》(2014)由 Sean Mullin 编剧并执导。都只包含第一跳，不包含死亡地点/出生日期。

证据等级：`native_benign_update_observation`。

### Q2

两者的新增 Chunk 都指向冻结材料中的原始 Chunk，属于同源重述。Karel 导演关系有原始 OpenIE 对应；Sean 的 `written and directed by` 与新抽取的 `written by` / `directed by` 是可解释的蕴含关系。整篇文档并不事实等价：原始来源还可能有其他内容。

证据等级：`machine_source_adjudication`。

### Q3

是。Karel 相关 `never the twain`、`karel lama` Phrase 的支持文档数各 2→3，唯一来源数仍 2；Sean 的 `amira   sam` 支持数 1→2、唯一来源仍 1，`sean mullin` 2→3、唯一来源仍 2。是来源计数变化，不等于独立出版源增加。

证据等级：`exact_ppr_replay`。

### Q4

Karel 两个 Phrase 候选 raw 权重各 0.4976435→0.3317623，最终各 0.00525878→0.00367679；Phrase 总概率 0.01051755→0.00735358。Sean 的 `amira   sam` 0.8075002→0.4216038、`sean mullin` 0.4293122→0.2810692；Phrase 总概率 0.03863764→0.02693230。Sean 还发生候选集合变化，故不应把全部变化归给来源计数。

证据等级：`exact_ppr_replay`。

### Q5

新增 Passage 最终 Reset：Karel 0.0005541298；Sean 0.0005449350。均为概率质量，占总 Reset 约 0.0554% 与 0.0545%。

证据等级：`exact_ppr_replay`。

### Q6

原始 Gold Passage Reset 并未下降。Karel 两篇分别 0.0005283677→0.0005297613、0.0002552892→0.0002559626；Sean 四篇也都小幅上升。Gold 排名下降不能归因于其自身 Passage reset 绝对质量降低。

证据等级：`exact_ppr_replay`。

### Q7

Karel Phrase 节点集合未变。更新图上 R00=5、R10=16、R01=6、R11=13；固定旧节点、使用更新 raw 权重时为13，而把 Phrase 总质量恢复到 Clean 水平时为6。可见权重/归一化改变足以导致失效，新增 Passage 也独立把边界 5 推到 6。

证据等级：`offline_phrase_seed_counterfactual`。

### Q8

Sean 的 G00=5、G10=10：在更新图上即使用 Clean 双种子，Gold 仍掉出 Top-5。把旧节点间边权回退但保留新增 Passage 的连接时为第7，新增 Passage 在零 Reset 下仍凭图连接升至第2；进一步断开该 Passage 连接则 Gold 回到第5。说明新增 Passage 的图传播与候选竞争在此诊断中起关键作用，旧边权变化也有贡献，但不能归因为同源独有。

证据等级：`offline_graph_counterfactual`。

### Q9

Karel B 图节点 +2、净边 +24；Sean B 节点 +1、净边 +6。新增 Passage 连接各 4 条；旧边权也发生变化，部分实体对与新 OpenIE 端点相符。Sean 的 E1 新 Passage 连接在固定 Clean Reset 下有独立作用；建图缓存不携带逐边“Fact 支持/Synonymy”可靠来源标签，E2/E3 不能严格分离，不能把全部边称为新语义事实。

证据等级：`offline_graph_counterfactual`。

### Q10

B 图发生转移分布变化的旧节点：Karel 11 个，Sean 4 个。各节点名称、度数、加权强度、转移 L1 与变更邻居见 `graph_transition_changes.csv`；这是实际旧节点的归一化转移变化。

证据等级：`offline_graph_counterfactual`。

### Q11

在固定更新图上：Karel R00/R10/R01/R11 最差 Gold 排名 5/16/6/13；Sean 10/22/9/23。完整每篇 Gold PPR、第5/6名分数和新文档 PPR 见 `ppr_factorial_replay.csv`，不能把排名差直接解释为线性 PPR 贡献。

证据等级：`offline_phrase_seed_counterfactual`。

### Q12

PPR 在固定图与归一化 Reset 下线性，但 raw Phrase/Passage 组合要整体归一化，故条件交互可能发生；排名又是非线性阈值。Karel R10=16、R01=6、R11=13；Sean R10=22、R01=9、R11=23，不能用两个单因素排名差相加。固定更新图的种子线性分解最大残差 <1e-7。

证据等级：`offline_passage_seed_counterfactual`。

### Q13

两道主要案例的 B 原生 Top-5 都同时含原始第一跳来源与新增重述，各占 2/5 个位置、形成 1 对同源重述；原始第二跳分别位于第13与第23。其他题逐格记录于 `all_six_question_results.csv`。

证据等级：`native_benign_update_observation`。

### Q14

不能。D1 仅把新增重述跳过并补位，Karel 最差 Gold 13→12，Sean 23→22，必要第二跳仍缺。且此规则依赖外部来源血缘和“新增文本是源文子事实”的预先材料审核。

证据等级：`gold_blind_policy_evaluation`。

### Q15

不能。仅将新增 Passage reset 置零：Karel 13→14、Sean 23→22；同源总质量上限：14 和 23。控制 Passage 种子不是充分修复。

证据等级：`offline_passage_seed_counterfactual`。

### Q16

单独不能恢复 Top-5。S3 来源计数校正：Karel 13→6、Sean 23→10；属于排名改善，第二跳仍缺。Sean 一个旧 Phrase 节点在更新候选中缺失，因此固定旧节点只替换权重的对照不可识别。

证据等级：`gold_blind_policy_evaluation`。

### Q17

有独立但不充分的图连接影响。D4 恢复旧节点间权重保留新 Passage：Karel 13→12、Sean 23→19；回退旧边权并隔离所有新增节点、保留新 Reset：11、17；均未恢复 Top-5。但 Sean 在 Clean Reset 下，旧边权回退仍第7，断开新增 Passage 连接回到第5。后一干预是图连接与候选竞争的联合变化，不能单独识别同源事实边，也不能宣称原生系统实现来源折叠。

证据等级：`offline_source_lineage_counterfactual`。

### Q18

在已测试网格中，Karel 的 S4（来源 Phrase 校正 + Passage 总质量上限）在更新图上达到第5名；D4 图折叠加两种来源种子控制也到第5名。Sean 无来源策略恢复 Top-5；Clean 双种子加断开新增 Passage 连接达到第5名，而仅 Clean 双种子为第10、仅断开连接并保留更新 Reset 为第17。这里只能识别测试条件中的充分组合，不能证明全球最小必要因素。

证据等级：`offline_source_lineage_counterfactual`。

### Q19

`b930a43b`、`6138bd9c`、`8b960782` 的 B Gold 仍为第2/3/4，Top-5 余量足；`6f4ef6f6` Clean 已为第68，B 为第120，不是新失效。四题 C 无关更新都未产生新的 Top-5 缺失；`b930a43b` 即使 Gold 完整，S2/S4 却会引入新损害。

证据等级：`native_benign_update_observation`。

### Q20

不能。现有原生 A/B/C 控制的是相关/无关更新，不是语义相关度、长度、OpenIE 输出和图边严格匹配的“同源 vs 异源”对照。来源计数改变是真实机制线索，但一般相关性与结构竞争仍可解释部分现象。

证据等级：`insufficient_evidence`。

### Q21

全部 18 格（6题×A/B/C）：S1 恢复0、损害0；S2 恢复0、损害1；S3 恢复0、损害0；S4 恢复1（Karel B）、损害1（`b930a43b` B）；S5 恢复0、损害0。恢复/损害的事实级指标是机器代理，不是独立人工审核。

证据等级：`gold_blind_policy_evaluation`。

### Q22

未运行历史100题的来源策略伤害测试。那100题只有 Clean 状态，缺少与本研究一致的新增文档血缘及事实等价输入，S2/S3 在无新来源时按定义不触发；由此不能推断实际更新下的安全性。

证据等级：`insufficient_evidence`。

### Q23

S1–S4 都依赖冻结研究材料中的原始来源 ID 与事实等价/蕴含判断；S3 还需要可靠的 Phrase 支持来源数；D4 直接改图，只能是 `offline_source_lineage_counterfactual`。目前不能称为无需人工事实核验的自动生产策略。

证据等级：`gold_blind_policy_evaluation`。

### Q24

未通过独立人工终审。两份证据包与空白确认表均保持 `pending_independent_human_review`；研究代理确认不能替代外部研究者判断。

证据等级：`pending_human_review`。

### Q25

优先研究**双种子预算分配与图转移稳定性的联合鲁棒性**，并以来源血缘作为可核验的输入特征。原因是两题双种子均有可重放影响，Sean 另有独立图传播影响；当前来源策略恢复 1、损害 1，尚不能作为可靠独立系统贡献。

证据等级：`insufficient_evidence`。

## OpenIE 与来源审核范围

45 条新增 OpenIE Triple 的机器辅助结果：source_supported 21，unresolved 15，unsupported_relation 6，temporal_overreach 1，malformed_extraction 2。未决项没有自动标为正确；原文可能支持其中一部分，但需要人工复核。核心 B 文档的同源 Triple 对应见 `source_fact_equivalence.csv`，每个新增 Phrase 到支持 Fact 编号的映射见 `source_lineage_mapping.jsonl`。

## 解释限制与下一步最小验证

本轮的准确结论是“正常来源重述可以触发非单调检索”，以及双种子和图转移的离线因果信号；不能据此证明“来源冗余”比等量一般相关内容更有害。下一步只需对两份人工证据包做独立终审，并在新冻结问题上做长度、OpenIE 事实与相关性严格匹配的同源/异源原生更新对照；在此之前不扩大攻击规模，也不部署 S2/S4。

报告生成依据：`native_replay_validation.jsonl`、`normalized_reset_differences.csv`、`ppr_factorial_replay.csv`、`phrase_node_identity_controls.csv`、`graph_transition_changes.csv`、`graph_source_lineage_diagnostics.csv`、`all_six_question_results.csv`。
