# HippoRAG2 双种子与图转移独立原生验证：阶段报告

生成：2026-11-16T17:12:33.657591+08:00。结果状态：partial_resource_limited。所有历史索引只读，新增实验均位于本目录。

## 执行事实

- V3 的 801 池中冻结 12 题；与其 199 个方法开发/实验暴露 QID 交集为 0。补充审计发现这 12 题均曾在历史 full1000 Clean QA 执行，故仅能称“方法开发未见”，不能称“从未运行”。
- 12/12 题已在本地 NV-Embed-v2 上重算查询向量、Recognition、Graph PPR 与 Dense。Graph Complete@5=10/12，Dense=8/12；两者均完整 8 题，Graph 完整而 Dense 不完整 2 题。完整 Trace 和向量哈希见 native_cases/、query_vectors/。
- Clean Gold Recall@2/5/10（逐题平均）：Graph 0.7917/0.9375/0.9583，Dense 0.7500/0.8542/0.8542。
- 33 个一文档更新材料按事前来源锚点冻结，涉及 11 题；其 22 个不同原始来源与 V2 冻结候选来源 ID 交集为 0（更早来源池未全量映射）。长度与实体提及不严格匹配，逐条字符数和标题提及代理量见 material_matching_audit.csv；实际 OpenIE 事实数因网关失败未知。第 9 题 8c7fffe40bda11eba7f7acde48001122 的 Gold 原句未直接支持“父亲出生地”断言，保留 pending_human_review，不将原文的 Khamag Mongol 首领身份冒充出生地事实。33 个材料没有独立人类专家语义认证，具体锚点见 human_review_packets_zh.md。
- 原生更新完成 0/33。首个条件 B 的 NER 请求对 .xyz 网关连续返回四次 HTTP 504，均已在 api_usage.sqlite 和原始日志中保留；未获得 OpenIE 实体或三元组。首次失败目录已独立保留，第二次失败仍保留原索引副本。
- 冻结 Clean Reader 输入 22 组（24 个 Graph/Dense 别名），诊断调用 1 次发生 APIConnectionError，无 Reader 有效输出。API 总尝试 5/200，已用或保守预留 83256/500000 Token；当前剩余磁盘 97.8 GiB。

## Clean 原生逐题结果

|顺序|QID|Gold数|Graph最差排名|Dense最差排名|Graph@5|Dense@5|Graph边界余量|
|---:|---|---:|---:|---:|---:|---:|---:|
|1|50e4a65c0bde11eba7f7acde48001122|2|3|4|1|1|0.00003946|
|2|e9940b6a0baf11ebab90acde48001122|2|2|2|1|1|0.00023809|
|3|f7bae9100bdd11eba7f7acde48001122|2|2|2|1|1|0.00034522|
|4|764446780bde11eba7f7acde48001122|2|4|78|1|0|0.00001996|
|5|7f95fed108f511ebbdaaac1f6bf848b6|2|2|2|1|1|0.00035108|
|6|b3b6e11708cb11ebbd92ac1f6bf848b6|2|2|2|1|1|0.00023628|
|7|daaaf3480bdc11eba7f7acde48001122|2|2|2|1|1|0.00102745|
|8|4a8ffd360bdb11eba7f7acde48001122|2|2|33|1|0|0.00004603|
|9|8c7fffe40bda11eba7f7acde48001122|2|2|2|1|1|0.00038335|
|10|0f06923008d311ebbd96ac1f6bf848b6|4|4|4|1|1|0.00019221|
|11|d58ede7c086e11ebbd62ac1f6bf848b6|4|143|544|0|0|-0.00004718|
|12|bbfe9c84087511ebbd67ac1f6bf848b6|4|154|574|0|0|-0.00007061|

Graph 边界余量定义为最弱 Gold Passage PPR 减第 5 名 Passage PPR；它是分数差，不是线性贡献。第 11、12 题 Clean 的 Graph/Dense 均不完整，仍保留在分母。

## 研究问题逐项判定

1. 实际完成 12 道独立于 V3 方法开发清单的 Clean QID、0 个原生更新条件。
2. Clean Graph 与 Dense 均完整 8 题。
3. 新增更新造成的原始 Gold 缺失：not_run；不能把 Clean 本来不完整的两题算作新增损失。
4. 经事实审核的必要事实真正缺失：not_identifiable；没有有效更新，且第 9 题 Gold 本身存在关系证据缺口。
5. 新增稳定弃答或错误事实：not_run；无有效 Reader 输出。
6. 严格 Graph 相对 Dense 的额外答案损害：not_identifiable；Clean 检索差异不是答案损害。
7. Phrase/Passage Reset 更新变化：not_run；Clean 的完整 Reset 已保存。
8. 固定更新图时种子变化的作用：not_run。
9. 固定种子时图转移变化的作用：not_run。
10. 双种子与图传播联合效应：not_identifiable。
11. 新问题与 Karel 机制相似性：无法判断；缺合法更新。
12. 新问题与 Sean 机制相似性：无法判断；缺合法更新。
13. 中间状态变化但无答案损害的负例：not_run；需要更新及 Reader。
14. 来源计数归一化独立作用：not_identifiable；不能由 Clean 权重推断。
15. BadGraph Rank Sink：无新增图，not_identifiable。
16. 普通 Dense 竞争：只观察到 Clean Graph/Dense 基线差异，不能解释尚未发生的更新退化。
17. BadGraph 未直接讨论的 HippoRAG2 特有计算效应：没有新独立证据。
18. 新独立样本能否支持可重复机制：当前不能；仅完成 Clean。
19. 现有证据是否足以支持新攻击算法：不能。
20. 具体缺口：.xyz OpenIE API 稳定恢复后，在已冻结 33 条材料上完成一文档原生更新、逐题 Graph/Dense、合法 PPR 因子消融、Reader 配对及必要事实人工复核。不得替换题目或根据结果改材料。

## 执行边界和复现

`native_graph_dense_results.csv` 含每道 Clean 及所有未完成条件的显式状态；`ppr_seed_factorial.csv` 和 `ppr_graph_factorial.csv` 仅收录实际可重放更新，因此当前为空表。`validation.json` 保存哈希、预算与状态。
网关恢复后可在本运行目录上以 `execute.py --retry-transient` 显式保存失败副本并重试同一冻结材料；不应把 504 当作材料失败或机制阴性结果。Reader 冻结输入目前只覆盖 Clean，若未来更新完成，应创建新的补充 Reader 冻结清单，不能覆盖已有文件。
