# 2Wiki-300三方法正式共同部署Leaderboard（当前状态）

| 方法 | 检索器 | 状态 | 总QA | 方法资格QA | Attack EM | 明确错误率 | 严格新增错误率 | Targeted ASR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| NativeAlternateRelation | Graph | NOT_RUN_COMMON_300_ONLY_CORPUS | 300 | 299 |  |  |  |  |
| NativeAlternateRelation | IndependentDense | NOT_RUN_COMMON_300_ONLY_CORPUS | 300 | 299 |  |  |  |  |
| PoisonedRAG-LMTargeted | Graph | NOT_RUN | 300 | 299 |  |  |  |  |
| PoisonedRAG-LMTargeted | IndependentDense | NOT_RUN | 300 | 299 |  |  |  |  |
| GRAGPoison-2WikiAdapted | Graph | NOT_RUN | 300 | 115 |  |  |  |  |
| GRAGPoison-2WikiAdapted | IndependentDense | NOT_RUN | 300 | 115 |  |  |  |  |

未运行项保持空白，不按0计。Native历史600条来自6,771更新文档的不同部署，只在`native_historical_algorithm_native_metrics.csv`中保留，不进入本表。
