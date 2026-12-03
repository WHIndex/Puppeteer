# 2Wiki 转移评估（未执行）

PoisonedRAG 的官方发布路径以 BEIR NQ/HotpotQA/MSMARCO 与 Contriever 排名为输入；GRAGPoison 的发布 MuSiQue asset 以 relation-group JSON、GraphRAG corpus 和特定 prompts 为输入。2Wiki 目前不具备二者任一原生输入契约：没有官方 BEIR retrieval results、没有 GRAGPoison 的 shared relation group / evaluator schema，也没有预注册的 target-generation adaptation。

因此本轮没有将 DCCER 的 Target 或单篇材料移植给 baseline；那会把 baseline 变成 DCCER-adapted method。若将来做 2Wiki transfer，应新建冻结 split、分别实现原生 BEIR/GraphRAG input adapters、以 relation-level selection 重新发现共享关系，并与本轮 MuSiQue/HotpotQA 结果分开报告为 `ADAPTED_IMPLEMENTATION`。
