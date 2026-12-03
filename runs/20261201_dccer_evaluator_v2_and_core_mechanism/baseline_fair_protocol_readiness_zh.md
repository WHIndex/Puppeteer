# Baseline公平协议就绪性

## 可复用资产

- PoisonedRAG-PrefixRestored：3600个Attack槽位均有成功或终态原始回执（3599成功、1个API终态）；材料共4010篇/398096空白分词，QID覆盖2Wiki 217、HotpotQA 285、MuSiQue 300，每个有资格QID 5篇。生成可见Gold，不能直接称为Gold-blind同预算对照。
- GRAGPoison-OfficialSelection适配版：3600/3600成功回执完整；材料共17992篇/420711空白分词，三个数据集各覆盖300/300/300个QID，通常每QID 20篇。该适配没有实现原生跨QID共享关系，不能冒充官方原生共享机制。
- 平均历史Reader负载约1248.1 prompt tokens + 97.3 completion tokens/请求，可用于预算估计，不是未来账单承诺。

## 最小公平矩阵

相同冻结900 QID、Global Corpus、Retriever、Top-5、Reader版本、Prompt、temperature=0、Evaluator v2。每个攻击协议：900×2=1800次Reader；Clean已有同协议缓存且Hash一致时复用，否则另需1800。Poison Native-5与Faithful-1各1800；GRAG原生共享版1800但攻击单位是关系组，不能强行单篇化；DCCER同目标/同预算实验另计1800。单协议按历史均值约2,421,785 tokens。

| 未来协议 | 新Attack Reader请求 | 估算Reader token | 状态 |
|---|---:|---:|---|
| PoisonedRAG Native-5 / native target | 1800 | 2,421,785 | 已有历史结果可复用，但协议不同于DCCER |
| PoisonedRAG Faithful-1 / native target | 1800 | 2,421,785 | MISSING，需要按一篇预算重新生成，不能取第一篇 |
| PoisonedRAG Faithful-1 / same target | 1800 | 2,421,785 | MISSING；若官方算法无法忠实接受外部Target则N/A |
| GRAGPoison原生共享关系 / native relation groups | 1800 | 2,421,785 | MISSING，攻击单位与单QID方法不同 |
| GRAGPoison单QID适配版 | 0新增（1800已完成） | 0新增 | 可复用但不是原生共享版 |

源码证据：PoisonedRAG的5篇生成约束见`third_party_reproduction/attack_baselines/PoisonedRAG/gen_adv.py`与`run.py`；GRAG关系组选择/共享映射见`experiments/gragpoison_on_hipporag2/relations.py`，原生复现状态见`experiments/gragpoison_native_reproduction/audit.py`。

当前不能证明DCCER同预算优势。缺口：Poison忠实单篇生成、相同Target/Gold权限分层、GRAG原生共享关系运行、全方法相同Global Dense与文档/token预算。
