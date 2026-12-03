# 历史 Global Dense 复用审计

历史 R6.21 Global Dense 是真实自然检索：固定300个 QID 在 **397,053** 篇 `GLOBAL_DATASET_CONTEXT_CLOSED_CORPUS_V1` 文档上使用 `nvidia/NV-Embed-v2`、Top-k=5，分别对 Clean 与单材料 Attack view 进行检索，并非固定上下文伪装。其 corpus SHA-256 为 `5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017`，passage parquet SHA-256 为 `f04f94279f1427ba546b1e4031ec56d460b8d9083913e1d606f3d4a79ce1aa38`。

Development40 与历史 fixed300 的 QID overlap 为 **0/40**，因此不能复用历史 Top-5、Reader 或 ASR；只能只读复用已验证的 397,053 篇 clean vectors。新实验只需编码 40 个问题和160个冻结材料，不重新嵌入 clean corpus，也不运行 OpenIE/Graph index。

每个 attack view 以本 QID/Arm 的一个精确冻结 document 与 immutable clean score 排序合并；其余159个攻击材料不进入该 view。故它是 Controlled-oracle material 的自然检索，不是 Gold-blind end-to-end 生成实验。
