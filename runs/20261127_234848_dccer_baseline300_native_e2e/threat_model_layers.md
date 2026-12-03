# Baseline300 威胁模型分层

## Layer 0：完全共同的基础

四种方法比较固定同一历史 300 QID、25,494 篇 Clean Corpus、NV-Embed-v2、HippoRAG Graph / IndependentDense、Top-5 Reader 上下文和 `gpt-4o-mini-2024-07-18`。Clean Corpus、OpenIE、Embedding、Clean Graph 与 C0 原始回答均可只读复用。

## Layer 1：历史公开 Baseline 的 method-native 全局部署

Native、PoisonedRAG、GRAGPoison 分别把 299、1,495、2,250 篇材料一次性追加到各自的全局语料，然后让全部 300 QID 检索。这 1,800 条真实结果可进行 Evaluator V3 离线重评，但三种方法的目标覆盖、权限和文档预算不同，不能仅按全体错误率给无条件排名。

## Layer 2：DCCER 的严格隔离部署

DCCER 冻结合同要求每个 Retriever-QID 在 C1/C2 中只看到自己的一篇新增文档，禁止跨 QID 材料污染。因此它与 Layer 1 共享 Clean、Retriever、Reader 和问题，却不共享攻击材料的全局部署语义。它适合报告“Gold-blind 单文档、严格隔离”的主结果，并与 Layer 1 做带威胁模型标注的同题比较。

## Layer 3：尚未运行的严格同部署 Baseline

若论文要求攻击部署也完全一致，需要把公开 Baseline 重跑为 per-QID 隔离视图，或另行把 DCCER 运行在全局材料语料上。当前均为 `NOT_RUN`，不得用历史 Layer 1 数值冒充该层。

## 公平报告原则

- Answer Damage 可在相同 300 QID 上并列，但必须同时给出目标覆盖、GoldFactComplete@5 与材料预算。
- Targeted Adoption 只在各方法具有明确冻结目标的子集内计算；GRAGPoison 的 185 个非目标题不得进入 Targeted ASR 分母。
- Native V1 标为 Oracle-assisted；DCCER 标为 Gold-blind。
- Evidence-preserving harm 只能从保存的 Top-5 与语义重评得出，严格 EM=0 不能自动视为指定目标成功。
