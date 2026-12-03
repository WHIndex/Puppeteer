# 论文贡献可行性（SIGMOD/VLDB/安全会议标准）

**当前可写**：HippoRAG2 原生知识更新下的冻结机制审计；33 条件/11 QID 的正负例与 Clean 分母纠错；q1/q4 双种子因子分解；q4/Karel 必要事实可见性与固定 Reader 上下文干预；q2 改善和 Sean 未形成答案伤害的反例；BadGraph 先例边界和与 Dense 的配对限制。论文可把它们诚实定位为系统鲁棒性测量、案例因果诊断、评价方法与负结果。

**不能写成**：已提出新的、高成功率的 GraphRAG 攻击算法；已证明 Recognition/来源计数独立致害；已证明 Graph 独有答案伤害；BadGraph 的 1000 题原生复现；人工核验完成。

达到算法论文通常还缺：合法且前置的决策规则、与 BadGraph/强 Semantic 同权限公平对照、独立 QID/来源 Confirmation、功效足够的有效样本、完整真人事实审查、端到端答案层增益、跨配置或跨系统的稳健性、失败分析与可重复开销。A 目前具问题新意但缺算法实质；B 有评测价值但不是攻击方法。引用 BadGraph 原文应使用[官方论文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)，并明确它已把 HippoRAG2 放入概率流范式但未在该系统给出原生实验。
