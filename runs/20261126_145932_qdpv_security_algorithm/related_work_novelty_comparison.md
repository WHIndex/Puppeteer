# 相关工作与独立性核查

本比较只使用论文正式页面/论文正文；本轮实际运行的 `nli_deberta` 是我们的透明离线重新实现，不称为任何论文的官方实现。

| 工作 | 主要目标 | 依赖表示/验证 | 不确定性与冲突 | 与 QDPV 的关系 |
|---|---|---|---|---|
| HoG-GRAG | 在生成前检测并修复 GraphRAG 污染子图 | 将问题分解为有序子问题；逐跳候选为空或多于一个即触发；回溯并从全图补最小证据 | Hop Failure/Hop Ambiguity 是污染信号；依赖全图、轻量 LLM 与图修复 | 都利用逐跳结构。QDPV 不修图、不把“无候选”直接当风险，而将抽取缺失保留为 UNKNOWN 并按需回查 Reader 原文，输出来源 span 证明。 |
| GroundRAG | 防止推理链中间步骤无依据，生成前 Retrieve–Verify–Generate | 类型化依赖链、逐步 passage grounding，未决步骤通过验证中间答案形成新查询修复 | 不充分链被丢弃 | 与 QDPV 最接近，显著削弱“类型化逐跳验证”本身的新颖性。QDPV 剩余的可检验差异是：后生成答案审计、抽取层不确定性、四值冲突语义、查询关键边的按需原文证书与成本。 |
| CiteShade | 攻击并防御 citation laundering | 以来源删除/反事实影响验证哪个来源驱动答案 | 关注引用归因而非多跳关系完备性 | 反事实来源因果性与 QDPV 的关系路径证明互补；CiteShade 不解决 OpenIE 漏抽或中间实体绑定。 |
| PURPOSE | 通过 proxy-fact-grounded update 绕过冲突裁决 | 黑盒攻击构造，令注入材料看似与参考事实一致 | 研究“非正面冲突”攻击 | 是攻击而非 Gold-blind 证据审计器；说明只检测显式文本冲突不足，支持 QDPV 必须检查完整依赖绑定。 |
| GraphRAG under Fire / GRAGPoison | 利用共享关系注入、关系增强与叙事生成攻击 GraphRAG | 共享 KG 关系覆盖 | 不提供四值证据审计 | 威胁来源，与 QDPV 的防护/审计目标不同。 |

## 关键正式依据

- [HoG-GRAG 正式 ACL 论文](https://aclanthology.org/2026.acl-short.47.pdf) 明确以 hop failure 和 hop ambiguity 作为检测信号，并通过回溯、全图查询和最小证据注入修复子图。
- [GroundRAG 正式 ACL Anthology 页面](https://aclanthology.org/2026.findings-emnlp.336/) 明确提出类型化 dependency chain、逐步 passage grounding、验证后再生成。
- [CiteShade arXiv](https://arxiv.org/abs/2609.15660) 的目标是 citation laundering，并以来源反事实影响处理实际驱动来源。
- [PURPOSE arXiv](https://arxiv.org/abs/2608.04756) 是以 proxy facts 构造非正面冲突更新的攻击。
- [GraphRAG under Fire arXiv](https://arxiv.org/abs/2501.14050) 的 GRAGPoison 核心是共享关系攻击、关系注入和增强。

## 创新性风险判断

类型化多跳链与逐跳证据验证已经被 GroundRAG 和 HoG-GRAG 明确覆盖，不能作为 QDPV 的独立主张。唯一可能独立、且必须由消融证明的核心是：

1. 将抽取缺失建模为显式不确定性，而不是 hop failure/风险；
2. 只对能改变最终四值状态的关系执行受约束原文恢复；
3. 以最小来源 span 证书区分 `CONTRADICTED`、`CONFLICTED` 和 `INSUFFICIENT`；
4. 在更低验证成本下同时降低误报并保留冲突定位能力。

如果“去掉原文回查”或“全部验证”消融不能分别显示性能和成本贡献，则 QDPV 更适合作为工程化审计组合，而非安全 A 会的独立算法贡献。

