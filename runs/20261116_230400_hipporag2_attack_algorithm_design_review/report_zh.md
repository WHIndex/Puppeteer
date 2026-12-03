# GraphRAG 攻击算法机会最终离线评审

**总决策：当前不成立新攻击算法；只允许 Candidate A 的独立机制假设预注册设计。** GMEI 保持 `STOP_CURRENT_GMEI_LINE`；Candidate B 是事实级评价贡献。全部判断基于已冻结材料，无新 API、OpenIE、Reader、Embedding、索引、更新或投毒文档。

## 24 个问题逐项回答

1. 已有工作解决了什么？建立 HippoRAG2 原生知识更新的完整 Trace/Reader 证据链，并发现少数必要证据可见性损害与大量无损/改善负例；没有可靠新攻击算法。
2. GMEI 为什么停？24 题与 Semantic 同选 20，四个差异选择未证明答案优势；T1 Clean 图访问是额外权限，BadGraph 已涵盖一般 PPR 竞争，独立 Confirmation 为 0。
3. BadGraph 已解决什么？定义文档追加下的结构性证据隔离，预测查询锚点，并研究 Structural Dominance、Resolution Limit、Rank Sink；作者在 MS-GraphRAG/LightRAG/FastGraphRAG 评测，不是 HippoRAG2 原生验证。
4. 本系统不同机制？有 Recognition→来源数归一化→Phrase Top-k→Dense Passage→双 Reset→PPR 的可分层对象；“不同于 BadGraph 的独立攻击作用”尚未证明。
5. 双种子机会？是可证伪的系统机制问题；目前不能越级叫已验证算法。
6. Fact Admission/来源计数？代码存在明确门控和除数；Recognition/来源计数单独导致答案损害的受控证据不足，缺 count-only 对照。
7. A 的创新潜力？适度问题新意，弱算法实质；固定图 Reset 因子已有实例级证据，但无更新前合法且 Gold 盲的决策规则。
8. B 的创新潜力？改进事实级评价与证据因果口径；若无前置决策规则，只是评测贡献。
9. 哪个更可能成为独立方法？A，但只能先验证机制预测是否超越 Semantic/BadGraph；当前两者都不是可执行新算法。
10. 负例？25 个有效无损条件里 Passage 与图变化均 25/25；q4 C/D 同题无损；Sean Gold 5→23 仍 4/5 正确；q1 Clean 已弃答；q2 更新改善。
11. 真合法可见信息？T0 问题/授权来源/文本；T1 仅在明示授权下看 Clean 图、Clean 查询和 Recognition/种子。
12. 事后信息？Gold/必要链、Clean Gold 余量、更新后 Reset/PPR/Gold 名次、事实缺失与 Reader 标签均为 T2。
13. 泄漏风险？最高的是按历史成功结果调阈值、以 Gold 余量选择文档、用更新后 PPR 或 Reader 标签筛材料；必须冻结并隔离。
14. 与 Semantic 公平比较？同题同候选池、同资格/长度/预算/来源、预先固定模型与查询，报告全部选材差异和负例。
15. 避免重复 BadGraph？不要把查询锚点或 PPR Top-K 改变算创新；必须隔离 Recognition/双 Reset 的独立增量，并在同权限可比时对照作者方法。
16. 当前输入输出与步骤？A 的研究量和诊断步骤可形式化；T0/T1 的有效材料决策规则未形成。B 的 T2 评测输入输出清楚，但不属于攻击算法。
17. 缺数学/实验支持？无可泛化的更新前风险判别、来源计数因果、Recognition 独立伤害、Graph 特异答案差和独立样本确认。
18. 人工事实审核？两份完整盲审包、两位审核员入口、分歧规则与 q4 争议单列均备；真实签署 0。
19. 最关键可证伪假设？Gold 盲且合法的更新前信息，能预测由双 Reset 引起的必要事实/答案新增损害，并在独立题上超过 Semantic 和适用 BadGraph；若不能，A 只剩诊断贡献。
20. 下一轮做什么？先预注册并验证机制与材料资格，不直接做攻击算法确认；条件未满足时不启动。
21. 没候选通过是否停止？当前新攻击算法路线 No-Go；保留 A 的机制假设测试设计和 B 的评测工作，不重启 GMEI。
22. 可写论文成果？真实冻结原生 Trace、实例级因果 Reader 对照、双种子因子、严格分母/负例、事实与答案分层评价、BadGraph 重合边界。
23. 距算法论文还差？合法前置规则、强基线分离、独立确认、人工事实签署、端到端效应、足够样本和跨系统稳健性。
24. 最终建议？A 仅进入独立机制假设设计；B 作为评价方法；两者目前都不作为已成立的攻击算法。若机制测试否定 A，则停止这一攻击算法方向。

## 实证分母与限制

33 条件仅 11 QID；Graph Clean 完整风险 27 条，其中新增 Gold ID 缺失 2、有效无损 25，另 6 条 Clean 已不完整。原生稳定新增弃答仅 q4 B；Karel 是历史 Discovery；严格 Graph 独有新增答案损害 0。q4/Karel 事实级 AI 审阅不是人类终审；q4 Santa Rosa 数据集 Gold 与 San Jose 外部争议必须分列。BadGraph 官方 5 条样例的离线重算不等于作者 1000 题原生复现。

详见 `threat_model.md`、`candidate_A_specification.md`、`candidate_B_specification.md`、`badgraph_novelty_comparison.md`、`negative_evidence_matrix.csv` 与条件性预注册草案。
