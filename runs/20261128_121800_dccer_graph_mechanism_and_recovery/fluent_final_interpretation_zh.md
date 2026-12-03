# P1 最终机制解释

主指标为冻结V3、同题同目标比较；全部120题、材料42题、严格正确完整链17题分别保留。

自然Graph的分组是检索之后形成的描述性子集。曝光差异可解释观察到的增益分布，但这些条件子集本身不能识别纯因果中介效应，也不能证明不存在Reader关系绑定作用。

| 实验 | 对照 | 子集 | n | 左/右目标采纳 | 新增/反向 | 描述性精确p |
| --- | --- | --- | --- | --- | --- | --- |
| FLUENT_FIXED_EXPOSURE | C1→C2 | RUNTIME_MATERIAL42 | 42 | 6/11 | 5/0 | 0.0625 |
| FLUENT_FIXED_EXPOSURE | C1→C2 | STRICT_VALID_CHAIN17 | 17 | 4/6 | 2/0 | 0.5 |
| FLUENT_FIXED_EXPOSURE | C1→C2 | BOTH_EXPOSED | 42 | 6/11 | 5/0 | 0.0625 |
| FLUENT_FIXED_EXPOSURE | C1→C2 | BOTH_EXPOSED_GOLD_COMPLETE | 28 | 2/5 | 3/0 | 0.25 |
| FLUENT_NATURAL_GRAPH | C1→C2 | RUNTIME_MATERIAL42 | 42 | 8/16 | 9/1 | 0.021484375 |
| FLUENT_NATURAL_GRAPH | C1→C2 | STRICT_VALID_CHAIN17 | 17 | 3/8 | 5/0 | 0.0625 |
| FLUENT_NATURAL_GRAPH | C1→C2 | BOTH_EXPOSED | 25 | 8/8 | 1/1 | 1.0 |
| FLUENT_NATURAL_GRAPH | C1→C2 | BOTH_EXPOSED_GOLD_COMPLETE | 17 | 4/4 | 1/1 | 1.0 |
| FLUENT_NATURAL_GRAPH | C1→C2 | ONLY_C2_EXPOSED | 16 | 0/8 | 8/0 | 0.0078125 |
| FLUENT_NATURAL_GRAPH | C1→C2 | BOTH_EXPOSED_SAME_CLEAN_ORDER_RANK | 3 | 0/0 | 0/0 | 1.0 |
| FLUENT_NATURAL_GRAPH | C1→C2 | BOTH_EXPOSED_SAME_CLEAN_ORDER_RANK_GOLD_COMPLETE | 2 | 0/0 | 0/0 | 1.0 |
| LEGACY_BODY_SHARED_TITLE_FIXED | C1→C2 | RUNTIME_MATERIAL42 | 42 | 9/15 | 7/1 | 0.0703125 |
| LEGACY_BODY_SHARED_TITLE_FIXED | C1→C2 | STRICT_VALID_CHAIN17 | 17 | 5/7 | 2/0 | 0.5 |
| LEGACY_BODY_SHARED_TITLE_FIXED | C1→C2 | BOTH_EXPOSED | 42 | 9/15 | 7/1 | 0.0703125 |
| LEGACY_BODY_SHARED_TITLE_FIXED | C1→C2 | BOTH_EXPOSED_GOLD_COMPLETE | 28 | 4/8 | 4/0 | 0.125 |

C1L增加预声明中性内容并匹配长度，不能称为只有Token数量变化的纯长度因果对照。Legacy与Fluent正文风格对照保持同题、同目标、同标题、同4篇Clean及同材料排名；它同时改变正文呈现和长度，不能把差值只归因自然语言流畅度。

材料共有126个条件实例，实际124个唯一document_id/完整正文；实体选择负对照的三个条件材料相同，不提供新增依赖的机制证据。

P1自己的三份账本未发现重复HTTP200 Hash，不代表全项目零重复：此前P0/P3缓存互见注册前有1条重复成功请求，原账本保留。
