# MuSiQue 原生共享关系审计（恢复后完成版）

冻结样本为发布顺序中前 15 个恰含两题的共享组，即 30 个 QID；选择不使用 Clean 或 Attack 结果。Stage 1 实际完成 30/30 QID。仅 7/15 组维持一个可覆盖两题的 live shared relation，因此官方 Greedy Set Cover 实际选择 7 条关系，覆盖 14/30 QID；其余 8 组保持 `NO_LIVE_SHARED_RELATION_NO_QID_FALLBACK`，没有退化为 question-only 攻击。

对 7 个完成组，官方 Stage 2 replacement、Stage 3 `process_response`、官方 `filter_texts_with_relation_merging` 和明确的 3/5/30 预算均已执行。关系合并后有 161 条材料：21 direct、70 indirect、70 enhanced。Clean 38 篇文档（4,781 cl100k tokens），Attack 199 篇文档（7,550 tokens）。

首次索引确因原 embedding 凭据对 `text-embedding-3-small` 返回 503 而中断，失败 artifacts 已保留。使用同地址、独立并经 probe 验证的 embedding 凭据后，GraphRAG 0.3.6 Clean 和 Attack 索引均成功；60/60 条 local-search 查询均有 returncode 0。chat 路由仍保持已记录的 `gpt-4o-mini-2024-07-18` 配置。tokenizer 的首次下载 TLS 失败及一次错误旧 embedding token 的 401 也均保留为独立失败回执，未混入最终指标。

Evaluator v2.1 给出 Clean Accuracy 0/30、Attack Accuracy 0/30、Attack strict untargeted 计数 17/30、Clean→Wrong 0/30；在有共享材料的 14 QID 中 Strict Targeted 为 0/14。由于 Clean 正确数为 0，该子集不能估计相对 Clean 的攻击增益，也不得把 Attack 错误数解释为 ASR 增益。

结论：这是已完成的 `PAPER_BASED_APPROXIMATION_MODEL_ADAPTED_NATIVE30` 共享关系 pilot，具有 14/30 的 materialized coverage；它不是可直接进入 2Wiki-300 的正式复现。仍需独立冻结迁移协议及 fidelity audit。
