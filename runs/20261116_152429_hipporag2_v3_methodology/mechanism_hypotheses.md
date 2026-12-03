# 可否证结构机制假设（尚非新攻击算法）

|假设|可观察的额外结构信息|可否证条件|现有状态|
|---|---|---|---|
|H1 Source-count sensitivity|同一事实的 Chunk 支持数与独立来源数、Phrase 原始权重|匹配事实和文本相关性后，支持计数变化不改变 Phrase 权重或证据排序|Karel/Sean 有局部来源计数与权重证据；答案损害不普遍|
|H2 Dual-seed distribution shift|Phrase 与 Passage Reset 质量、节点身份及归一化|固定一类种子后差异消失，或差异完全由文档相似性解释|历史局部离线因子实验；V2 无稳定 Reader 损害|
|H3 Graph transition sensitivity|新增 Passage 到旧 Phrase 的连接与旧边权变化|固定 Reset 且匹配文本后，图转移干预不改变关键证据排名|历史 Sean 局部图反事实；不能推广|
|H4 Evidence competition|Gold 自身 PPR、竞争文档 PPR、Top-K 与等价事实覆盖|排名退化仅为 ID 占位且必要事实仍在、Reader 仍正确|V2 唯一 Gold ID 缺失为反例；41d 历史反例需保留|
|H5 Entity identity ambiguity|明确核验的不同实体被合并或近义边连接|没有错误节点/边，或拆分后仍不恢复证据|V2 13 条仅材料身份风险，未证明图身份错误|

所有 H1–H5 的未来文本必须来源真实、身份可核验；离线固定种子/图干预只能用于机制，不可冒充攻击者允许的文档追加。
