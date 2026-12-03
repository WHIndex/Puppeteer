# Strict与Best-effort

Strict原样接受SGDPC的`accepted`结果。Best-effort先运行Strict；仅当Strict失败且冻结候选列表非空时，接管原排名第一候选。Tier 2要求已有来源文档和跨度但严格证明失败；Tier 3允许缺少验证来源，但仍要求bridge和target_predicate；无候选为Tier 4并继续弃权。算法不生成、不重排候选，也不读取Gold。
