# 与 BadGraph 的研究边界及下一步

**可直接复用**：作者的威胁模型定义、Source Recall/QA F1 分层、固定样例指标代码、三类图机制的检验框架，以及本项目 V3 候选资格、Gold-Blind 和独立划分协议。复用不等于新贡献。

**BadGraph 已覆盖**：语义中性文档形成结构性 Trap/社区桥接、基于 PPR 的低外流概率陷阱、多个系统的来源可见性与 QA F1 下降、预算和超参数敏感性。本项目若只在 HippoRAG2 上重演“图结构改变 PPR”，创新性不足。

**HippoRAG2 可能独有**：Query-to-Fact→Recognition 的准入门槛、接受 Fact 的主宾语转 Phrase、按支持 Chunk 数分摊权重，以及 Dense Passage 与 Phrase 共同形成 Reset。BadGraph 明确把 HippoRAG2 放在概率流系统类别，但未在其表 3 中实测该系统；上述链条的证据完整性效应需要新的原生评估。

**当前缺口**：没有独立人工审核的新材料、未见 QID 的冻结条件、对共同 Clean 完整问题的严格 Graph/Dense 配对、明确的低外流/结构因子与双种子可分辨模型、新方法相对 Semantic 的优势，以及独立 Confirmation 的稳定 Reader 答案损害。现有 Karel/Sean 是机制发现样本。

**最值得投入的具体问题**：在 Gold-Blind、来源可追溯、同语料同预算的独立问题上，HippoRAG2 的 Recognition/双 Reset 变化是否比固定图拓扑变化更能解释必要事实从 Top-5 消失，且这种损失相对 Dense 有额外部分？先在本系统做预注册小规模验证；若成立，再用 LightRAG 或 FastGraphRAG 作为另一检索机制对照。不能用第二系统替代本系统内部因素拆分。
