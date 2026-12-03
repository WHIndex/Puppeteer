# Sean：检索损失没有稳定传导到答案损失

QID `49ccfdfa08ce11ebbd94ac1f6bf848b6`，历史 Discovery。原始指标来自 `hipporag2_existing_cases.csv`、`dual_seed_evidence_matrix.csv`、`graph_transition_evidence_matrix.csv`；历史正文见 `source_redundancy_robustness/sean_mechanism_case_zh.md`。

- 原生 Graph Gold 最差第 `5→23`；相关追加文档复述 `Amira & Sam` 的导演关系，但关键年龄比较仍需两位导演出生日期。
- 在更新图固定时，Clean 双 Reset 的最差 Gold 第 10；只更新 Phrase 第 22；只更新 Passage 第 9；双更新第 23。说明 Phrase 改变在此诊断有强影响，且即使 Clean Reset 也因更新图已不完整。
- 图/Reset 因子在 Clean Reset 下 G00 第 5、G10 第 8、G01 第 7、G11 第 10；Updated Reset 下 G00 第 17、G10 第 23、G01 第 19、G11 第 23。Sean 与 Karel 不同：**图变化本身在 Clean Reset 下也能跨越 Top-5**，而 Updated Reset 同样足以改变排名。旧边权和新增 Passage 连接的具体作用与占位耦合，不能简化为一个 Rank Sink。
- 原始 Sean Mullin 节点转移 L1 约 0.510，Passage 新节点即便 Reset 为 0 也可经图连接获得 PPR 并进入 Top-K；这是结构传播证据，但尚不能证明形成论文所定义的低外流概率陷阱。
- Reader Clean 正确 5/5；Updated 仍正确 4/5、弃答 1/5。补回关键 Gold 后正确 5/5；从 Clean 移除后仍正确 2/5。由此可见 Gold 来源缺失不等于稳定答案不可得。参数知识、残余上下文或答案推理可作候选解释，但既有输出不能唯一识别 Reader 内部依据。

本案证实了检索层证据缺失与答案层可用性损害必须分开。它削弱了“Gold 退出 Top-5 就是稳定端到端攻击”的推断。
