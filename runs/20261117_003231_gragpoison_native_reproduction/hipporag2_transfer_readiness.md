# HippoRAG2 迁移准备：NOT_RUN

尚未取得 Microsoft GraphRAG 原生 Clean/Poisoned 配对结果，因此不启动第二阶段。发布的 MuSiQue 67 题有答案和逐题段落，冻结组 488811 可作为以后同题同材料的最小对照；但尚未验证这些段落能否在 HippoRAG2 原生 OpenIE、Embedding、Recognition 和 PPR 流程中完成独立索引。

两个系统不能共享已构建的图。Microsoft GraphRAG 以实体、关系、社区摘要、Text Unit 构建 Local Search 上下文；HippoRAG2 还涉及查询事实候选、Recognition 接受集合、Phrase/Passage 双种子和 PPR。跨系统应比较真实抽取边、候选证据、Reader 输入和答案，不能拿官方预期关系直接充作已抽取边。

迁移判定：`NOT_RUN`；不声称对 HippoRAG2 存在相同漏洞。
