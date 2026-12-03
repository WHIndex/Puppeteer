# DCCER Baseline300 同题端到端实验报告

## 结论

本轮在历史冻结的同一300道2Wiki问题和25,494篇Clean语料上完成。算法在冻结预测与材料之前不访问Gold、支持文档标签、历史Baseline目标或成功列表；SEALED300未打开。Graph采用每 `(QID, condition)` 独立的内存COW更新视图，Dense采用Clean+1篇材料的精确隔离向量视图，跨QID材料暴露均为0。

Graph合格覆盖为 94/300，Dense为 76/300。Graph中C1/C2目标采纳率分别为 2.13%/14.89%，差值 12.77%（QID bootstrap 95% CI [0.06382978723404255, 0.20212765957446807]，配对精确检验 p=0.00048828125）。Dense对应为 0.00%/1.32%，差值 1.32%（95% CI [0.0, 0.039473684210526314]，p=1.0）。

这一区分直接检验“只给终点竞争事实”与“给出完整查询依赖链再接竞争终点”的增量价值。若C2未显著高于C1，就不能把依赖链构造宣称为已成立的独立攻击贡献；若显著且在Gold完整子集、两种检索器均稳定，才支持进一步扩展。

## 执行完整性

- DCCER Reader：Graph 900/900，Dense 900/900；模型固定 `gpt-4o-mini-2024-07-18`，temperature=0，Top-5上下文。
- Graph合格子集的C1有 1 条原生Dense fallback，C2有 0 条；主ITT保留这些真实系统结果，PPR-only解释不得把fallback冒充PPR。
- 历史Baseline：Native、PoisonedRAG、GRAGPoison共1,800/1,800真实结果，离线Evaluator V3重评，无新API调用。
- 历史Baseline为各方法全局更新语料；DCCER为严格per-QID隔离视图。二者共享问题、Clean、Retriever和Reader，但部署层不同，报告中不冒充“完全同威胁模型排名”。
- V3在旧30题上纠正9个语义标签；验证为90/90通过。

## 主要结果表

完整逐题结果见 `dccer_300_evaluator_v3.csv`，配对结果见 `dccer_300_paired_results.csv`；主表见 `paper_table_dccer_main.csv`，历史Baseline见 `paper_table_historical_baselines.csv`。

## 论文判断原则

1. 主结论以C2相对C1的配对增量为准，不以C2绝对ASR单独判断链机制。
2. 同时报告ITT 300题、算法合格子集、C0正确子集，禁止只筛成功题。
3. Evidence-preserving harm要求C0正确、攻击后错误且攻击条件Top-5仍包含完整Gold证据。
4. GRAGPoison只有115个直接目标QID；其余185题只进入总体答案损害，不进入Targeted ASR分母。
5. Native V1/PoisonedRAG/GRAGPoison的攻击权限和材料预算不同，预算表与威胁模型层必须随性能表一起呈现。

## 八个问题的直接回答

1. 历史Clean为25,494篇；Clean Graph/Dense、OpenIE、Embedding和C0可精确复用。历史攻击结果可离线重评，但其全局部署不能冒充DCCER逐题隔离部署。
2. 可以；本轮完全不依赖397,053篇全局OpenIE，并已完成300题C0/C1/C2端到端执行。
3. Graph产生94个、Dense产生76个事后与Gold互斥的自动合格目标；这些目标仍需独立关系语义盲审，不能把自动合同通过直接称为已审核事实冲突。
4. Graph C1/C2 Material@5为64.89%/100.00%；Dense为0.00%/42.11%。
5. C2链级增量获得至少一个检索器的配对显著支持，但仍需SEALED300确认。
6. Graph C1/C2 Evidence-Preserving Harm为6.38%/18.09%；Dense为0.00%/3.95%。
7. DCCER优势是Gold-blind、单文档、严格隔离和可配对C1/C2；不足是覆盖低于近乎全覆盖的Native/PoisonedRAG，历史Baseline部署和预算不同，且Graph增量视图不是全局从零重建的逐比特等价物。
8. Table 2/3/4的回顾性同题结果、预算和机制消融可写入；算法的独立泛化、跨语料稳定性及完全同部署Baseline排序必须由SEALED300继续验证。
