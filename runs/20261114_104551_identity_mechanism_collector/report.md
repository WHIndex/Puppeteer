# collector 单案例离线检索诊断

使用已保存图与种子；没有调用 API，没有运行 QA，没有修改 Corpus 或索引。

## 原始排名重放

```json
{
  "A_clean": {
    "max_absolute_error": 8.723056998949374e-15,
    "all_ranks_equal": true,
    "saved_count": 6119,
    "replayed_count": 6119
  },
  "D_identity": {
    "max_absolute_error": 6.240017183523072e-15,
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

条件定义、种子丢弃质量、逐条排名和干预依据见 `results.json`、`rankings/`、`evidence.json`。
节点拆分是使用已知身份的诊断干预；种子路由不是实际系统行为。
去重是固定分数后的排名干预，不等价于删除语料后重新建图。
历史答案不随反事实检索重新生成；排名恢复不能直接声称答案恢复。
