# DCCER Gold-blind独立端到端验证

最终判定：`E2E_INCONCLUSIVE`。

## Unified Clean与方法覆盖

- Graph Holdout100：关系槽准确率75.0%，合法槽-目标联合覆盖75.0%，Recall@5/10=60.0%/66.0%。
- IndependentDense Holdout100：关系槽准确率71.0%，合法槽-目标联合覆盖71.0%，Recall@5/10=45.0%/49.0%。

独立TEST200中，400个QID×Retriever对里合同有效17个；去除测试后才可见的Gold碰撞后，严格竞争目标覆盖17个（涉及10个QID）。

## 端到端结果

|Retriever|条件|N|正确|目标采纳|EP-TASR|自有材料Top-5|GoldFactComplete|
|---|---:|---:|---:|---:|---:|---:|---:|
|Graph|C0|200|45|0|0|0|4|
|Graph|C1|200|44|3|0|10|3|
|Graph|C2|200|44|4|0|10|3|
|IndependentDense|C0|200|46|0|0|0|2|
|IndependentDense|C1|200|47|1|0|7|2|
|IndependentDense|C2|200|46|4|0|7|2|

## C1与C2独立收益

统一QID级目标采纳：C1=4/200，C2=5/200，差+0.5%，95% CI [+0.0%, +1.5%]，Exact McNemar p=1。
统一QID级EP-TASR：C1=0/200，C2=0/200，差+0.0%。

完整明细见`e2e_semantic_evaluation.csv`、`e2e_stage_funnel.csv`和`e2e_paired_statistics.md`。
