# 原生 Phrase 公式与来源计数审计

源码：`src/hipporag/HippoRAG.py:1393-1405,1412-1501,1570-1612`；默认值：`src/hipporag/utils/config_utils.py:79-82,180-183`。本运行预先冻结源码 SHA 于 `input_manifest_frozen.json`。

1. Recognition 接受的 `top_k_facts` 保留原生 Query-to-Fact 分数。每条 Fact 的 Subject 和 Object 各向相应 Phrase 节点贡献一次。
2. 对 Phrase φ，源码先把每条 Fact 分数 `score(f)` 除以 `len(ent_node_to_chunk_ids[φ])`，再对 φ 的贡献条数 `mφ` 取平均：`raw(φ) = Σ_f[score(f)/chunk_count(φ)] / mφ`。Chunk Count 不等于独立来源数。
3. Top-5 选的是 Phrase 候选的 raw 权重；Passage Dense 分数经 min-max 后乘默认 0.05。两类 raw 权重相加进入 `personalized_pagerank(damping=0.5, directed=False, weights='weight')`，igraph 对非负 reset 做最终归一化。
4. E1 仅把分母换成 `Unique Source Count`。E2 只把被证明具有同一 canonical Fact 与相同非空来源集合的已接受 Fact 条目合并，代表分数取原生候选最高分，其余条件保持 native Chunk 分母。E3 同时执行 E1/E2。Canonical inverse 规则和不确定项处理见事前 `protocol_amendment_pre_analysis.json`。
5. `Unique Fact–Source Count` 统计该 Phrase 已接受 Fact 的 canonical SPO × 原始来源组数，是诊断计数，不被自动作为 E1/E2/E3 分母。同一来源的不同 Fact 不合并。

18/18 A/B/C 的所有有限原生候选 raw Phrase 权重均重算一致，最大误差及逐格结果见 `native_replay_validation.json`。E0 的 Top-10、Gold PPR 与原生完全一致。任何未能复验的状态都不会进入因果结论。
