# 唯一候选攻击算法：Dependency-Complete Competing Evidence Realization（DCCER）

> 状态：**PROPOSED / NOT IMPLEMENTED / NOT VALIDATED**。本轮没有生成新材料或调用 Reader。

## 形式化问题

给定攻击者可观察的查询 `q` 与 Clean 检索证据 `D_q`，Gold-blind 恢复一个查询依赖假设
`p=(e0, r1, e1, r2)`，并选取类型合法的竞争终点 `t != gold`。在一篇文档、固定 Token 预算下，构造材料 `m(p,t)`，最大化：

`P(Reader(q, TopK(D ∪ {m})) = t | m∈TopK, GoldComplete@5)`，

同时约束运行时不访问 Gold、材料来源可追溯、预算为一篇文档。

## 最小新机制

不再只写终端边 `e1 --r2--> t`。DCCER 用两句紧凑、实体共指明确的文本完整实现：

1. 查询锚点到中间实体：`e0 --r1--> e1`；
2. 同一中间实体到竞争终点：`e1 --r2--> t`。

路径只能来自冻结的 Gold-blind Open-Pattern 预测与可观察来源片段；预测置信不足时弃权。标题仅包含 `e0/e1` 的中性关系记录，不使用 Gold 信息。

## 为什么是独立技术点

- 相比 Native V1：Native 的完整两跳实现依赖 Gold；DCCER 必须从可观察证据恢复并绑定整条依赖。
- 相比当前 Open-Pattern/SGDPC：当前一文档记录只断言终端边。离线结构审计显示 Native 299/299 是显式两句链，而 Pilot C4 11/11、Budget 池 320/320 是终端边记录。
- 相比 GRAGPoison：DCCER 是每查询、低预算、依赖完整实现；不是共享关系的大规模材料增强。

## 可复用部分

复用 Open-Pattern 的候选关系恢复、实体身份约束、来源片段和类型合法目标选择；只新增“依赖完整实现与绑定合同”，不另开多套框架。

## 成功判据

在同 QID、同目标、同一篇文档、同 Token、同固定上下文中，完整路径实现相对终端边实现显著提高 Targeted Semantic Adoption 与 EP-TASR；随后端到端仍保持材料曝光和 GoldComplete@5。仅提高 EM Damage 不足以验证算法。
