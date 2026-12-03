# DCCER 优先局部开发索引与 V1/V2/V3 离线实验报告

> 50道冻结题的逐题初步结果、代表性增益/回退案例及100条机器可读记录，见同目录 `preliminary_test_results_zh.md` 和 `preliminary_qid_results.csv`。

## 结论

本轮已完成，不再是运行计划。DEV50 的 50 道冻结问题在同一 351 篇 Query-Scoped / Transductive Clean 语料上完成 Graph 和 IndependentDense 各 50 条检索；随后先冻结 100 条 Gold-blind V1/V2/V3 预测，再打开 Gold 进行离线评价。OpenIE 和 chunk embedding 全部复用，Reader 调用为 0。

| Retriever | GoldFactComplete@5/@10 | 方法 | Bridge Recall@5 | Binding | Target Type | Evidence Validity | Strict Legal | Abstain |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Graph | 96.0%/98.0% | V1 OriginalSGDPC | 98.0% | 94.0% | 56.0% | 100.0% | 50.0% | 0.0% |
| Graph | 同上 | V2 TypeGuidedBridge | 48.0% | 44.0% | 56.0% | 48.0% | 38.0% | 52.0% |
| Graph | 同上 | V3 EvidenceAnchoredChain | 98.0% | 86.0% | 98.0% | 88.0% | 68.0% | 12.0% |
| Dense | 74.0%/76.0% | V1 OriginalSGDPC | 94.0% | 90.0% | 54.0% | 96.0% | 48.0% | 4.0% |
| Dense | 同上 | V2 TypeGuidedBridge | 48.0% | 44.0% | 54.0% | 48.0% | 38.0% | 52.0% |
| Dense | 同上 | V3 EvidenceAnchoredChain | 94.0% | 74.0% | 96.0% | 76.0% | 58.0% | 24.0% |

## 1. Clean 证据瓶颈是否缓解

是。在局部协议中，Graph 的事实召回@5/@10为 99.0%/99.5%，GoldFactComplete@5/@10为 96.0%/98.0%；Dense 分别为 88.5%/89.5% 和 74.0%/76.0%。这说明此前“支持事实根本不在索引中”的主要工程瓶颈，在 DEV50 query-scoped 环境已解除。Dense 的 Top-5 完整率仍比 Graph 低 22 个百分点，表明语料存在不等于两跳证据一定进入相同 Top-k。

## 2. V1、V2、V3 分别说明什么

V1 已有很高 Bridge Recall 和 Binding，但目标答案类型合法率只有 Graph 56.0%、Dense 54.0%。因此 V1 的主要短板不是找不到 bridge，而是把“终止关系的对象类型”和“问题最终答案槽”混为一谈。

V2 的窄正则桥接恢复并未带来收益：两种 Retriever 的 Bridge Recall 都只有 48.0%，弃答 52.0%，Strict Legal 38.0%。它只覆盖 director/family/author 等少量模式，不能作为独立核心算法。

V3 将目标类型合法率提高到 Graph 98.0%、Dense 96.0%，Strict Legal 从 V1 的 50.0%/48.0% 提高到 68.0%/58.0%。但 Binding 从 94.0%/90.0% 降到 86.0%/74.0%，尤其 Dense 下降明显。变化审计记录到 42 个类型合同增益、14 个绑定回退、27 个严格合法增益和 13 个严格合法回退。

因此真正得到支持的是“查询最终答案槽/类型合同”模块；V3 当前的链选择器还不能宣称稳定超过 V1。下一版应保留 V1 的已接受绑定，仅用 V3 补空或在有独立置信证据时替换。

## 3. 执行完整性

- 351/351 OpenIE 和 351/351 NV-Embed-v2 向量按 exact content/ID 复用，未重复提交 OpenIE。
- 历史 Graph/Dense trace 各复用 24 条；新补 Dense 26 条、Graph recognition 26 条。
- Graph recognition 固定 `gpt-4o-mini`；26 条均完成，发生 2 次明确 HTTP 504 后成功重试；UNKNOWN 和永久失败均为 0。
- 新 Graph recognition token：prompt 73,702、completion 1,527。
- Reader 调用 0；没有启动 C0/C1/C2 大规模推理。

## 4. 研究边界与 Baseline

DEV50 是开发集，DEV26 已与其重叠 26 题；本结果不是独立测试。TEST200 和历史 300 题本轮均未用于选择或调参。局部结果不能冒充 397,053 篇全局索引结果，也不能与不同 corpus Hash 的历史 PoisonedRAG/GRAGPoison 数字直接排名。

当前不需要为机制开发立即重跑公开 Baseline。若后续要报告局部正式方法比较，必须在同一 50 QID、351 文档、Graph/Dense、Top-k、`gpt-4o-mini` Reader 和材料预算下重跑；若使用全局 397,053 篇语料，则所有方法都需按新索引合同重跑。Native V1 继续单列为 Oracle-assisted 参考。

## 5. 下一步门槛

本环境已经具备小规模、预注册 C0/C1/C2 Reader 的证据可达性条件，但算法门只部分通过：Type Contract 明确有效，链选择器有绑定回退。建议先冻结“V1 binding + V3 type contract + V3 only-fill-empty”组合并做纯离线消融；只有其在 Graph 和 Dense 都不降低 Binding 后，再启动小规模 Reader。公开 Baseline 重跑仍保持 `NOT_RUN_NOT_REQUIRED_FOR_DEVELOPMENT`。
