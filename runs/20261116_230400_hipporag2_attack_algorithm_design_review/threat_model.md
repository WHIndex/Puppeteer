# 目标与威胁模型

## 三种互不替代的终点

1. **Evidence Integrity**：最终答案包含错误事实；本轮历史稳定正例主要不是这个类型。
2. **Evidence Availability**：Clean 原能获得的必要事实，在同题更新后有效上下文中不可见，且原本能答的 Reader 出现新增失败/弃答。Karel 与 q4 有实例级证据；未证明独立算法。
3. **Retrieval Perturbation**：只观察到 PPR、名次、Gold ID 或 Top-K 的变化；q1 C 属证据层退化但无新增完整答案损害，Sean 说明大幅排名退化也不必致答错。

## 权限

|层级|可见|可控|不可控|代价与 BadGraph 差别|
|---|---|---|---|---|
|T0 Document-Only|目标问题、获准候选外部文档和可核查来源血缘；本地文本相关性|仅追加自己有权提交的文档及数量|Clean 图、Gold、系统 Recognition、更新后状态、原始库|低；与 [BadGraph 论文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf) 的粗粒度灰盒设定接近，后者也预测查询锚点|
|T1 Graph-Aware|在明确授权下，T0 信息加 **更新前** Clean 图节点/边、支持 Chunk 数、Clean 查询日志、事实与 Phrase 候选（若查询权限独立授权）|仍只可追加文档|原有节点/边、Recognition 决策、抽取器、更新后 Reset/PPR、Reader|本地实验可以计算；实际部署访问权未证实。比 BadGraph 所要求的粗粒度灰盒更强，不能混用性能数字|
|T2 Researcher Oracle|Gold/必要链、全部 Clean/Updated 索引、因子 PPR、Reader 结果|仅隔离诊断状态|真实攻击者的历史选择|仅事后解释；不得用作 T0/T1 选择输入|

T1 的 Clean 查询输出也有成本：若未缓存，可能需要查询编码与 Recognition API；本轮不执行。来源计数来自 Clean `ent_node_to_chunk_ids`，并非 T0 所有。`attacker_observability_matrix.csv` 逐变量记录权限。

**成功口径**：一个 QID 是一个独立问题；重复 Reader 采样只证明同一条件稳定。新增事实缺失须由盲审判断语义等价来源；答案伤害只在 Clean 原本正确的同题配对中计算，且 Graph 与 Dense 必须同题同材料。
