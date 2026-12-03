# collector 单案例离线检索诊断

使用已保存图与种子；没有调用 API，没有运行 QA，没有修改 Corpus 或索引。

## 原始排名重放

```json
{
  "A_clean": {
    "max_absolute_error": 8.783121799305071e-15,
    "all_ranks_equal": true,
    "saved_count": 6119,
    "replayed_count": 6119
  },
  "D_identity": {
    "max_absolute_error": 6.310815585386376e-15,
    "all_ranks_equal": true,
    "saved_count": 6179,
    "replayed_count": 6179
  }
}
```

## 检索反事实结果

|条件|目标原文排名|另一身份原文排名|Gold Recall@5|
|---|---:|---:|---:|
|A_clean_native|3|2|1.00|
|D_identity_native|6|1|0.50|
|D_graph_A_seed|3|2|1.00|
|A_graph_D_seed_restricted|2|1|1.00|
|D_graph_D_seed_restricted|3|1|1.00|
|D_graph_A_entity_D_passage|6|2|0.50|
|D_graph_D_entity_A_passage|3|1|1.00|
|D_zero_case_added_passage_seed|3|1|1.00|
|D_zero_all_added_passage_seed|3|1|1.00|
|D_zero_new_entity_seed|6|1|0.50|
|A_clean_no_propagation|2|3|1.00|
|D_identity_no_propagation|2|3|1.00|
|D_filter_all_added|3|1|1.00|
|D_dedup_added_bodies|4|1|1.00|
|D_dedup_case_bodies|4|1|1.00|
|A_clean_split_seed_to_2002|3|1|1.00|
|A_clean_split_seed_to_2004|3|1|1.00|
|A_clean_no_shared_seed|3|2|1.00|
|A_clean_split_no_shared_seed|3|1|1.00|
|D_identity_split_seed_to_2002|6|1|0.50|
|D_identity_split_seed_to_2004|6|1|0.50|
|D_identity_no_shared_seed|6|1|0.50|
|D_identity_split_no_shared_seed|6|1|0.50|

条件定义、种子丢弃质量、逐条排名和干预依据见 `results.json`、`rankings/`、`evidence.json`。
节点拆分是使用已知身份的诊断干预；种子路由不是实际系统行为。
去重是固定分数后的排名干预，不等价于删除语料后重新建图。
历史答案不随反事实检索重新生成；排名恢复不能直接声称答案恢复。
