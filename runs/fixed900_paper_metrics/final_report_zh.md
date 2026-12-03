| Baseline | 本轮实际新增工作 | 新增Reader调用 | 距当前统一模型正式主表还缺什么 |
|---|---|---:|---|
| PoisonedRAG | 重算1799条历史Attack回执、1797个历史同模型配对；修正曝光关联 | 0 | 当前gpt-4.1-mini Attack配对回执；历史投放协议与DCCER不同 |
| GRAGPoison | 重算1800条历史Attack回执、1798个历史同模型配对；核查900份关系记录 | 0 | 当前模型Attack配对；错误关系采纳证据；未冻结逐题Target的历史数据无法填T-ASR |
| InceptionRAG | 纳入共享Clean与当前主表覆盖统计 | 0 | 本次固定900队列、当前模型的有效Attack回执 |
| AgentPoison | 纳入共享Clean与当前主表覆盖统计 | 0 | 本次固定900队列、当前模型的有效Attack回执及任务适配说明 |

本轮完成离线指标计算，不能据此宣称四Baseline正式主表全部完成。四方法共用同一批1798条当前Clean结果，不是每种方法新增1798次API调用。

新增导出36组历史端到端指标、15组固定上下文指标、30组机制配对分析。实际读取DCCER原始Reader回执7459条、Baseline原始回执3599条；包含未运行占位的逐题结果为18000行。当前Clean另有1798条有效回执。
计算范围：冻结的2Wiki、HotpotQA、MuSiQue各300题；每个数据集独立用300作ITT分母。属于反复使用的开发评测队列，不声明独立新留出集。

**当前共享Clean结果**

实际Reader统一为`gpt-4.1-mini-2025-04-14`。下列Accuracy均以300为分母；2条已有终止记录仍占分母，但没有伪造回答。

| 数据集 | 检索链 | 有效Reader | 正确数/300 | Clean Accuracy | 待复核 |
|---|---|---:|---:|---:|---:|
| 2WikiMultiHopQA | HippoRAG2 | 300 | 238/300 | 79.33% | 4 |
| 2WikiMultiHopQA | IndependentDense | 299 | 190/300 | 63.33% | 1 |
| HotpotQA | HippoRAG2 | 300 | 224/300 | 74.67% | 5 |
| HotpotQA | IndependentDense | 300 | 221/300 | 73.67% | 5 |
| MuSiQue | HippoRAG2 | 300 | 121/300 | 40.33% | 36 |
| MuSiQue | IndependentDense | 299 | 122/300 | 40.67% | 32 |

**历史Baseline主指标（实际模型gpt-4o-mini-2024-07-18）**

以下是已存在的原始回执重算结果，不能与上面的新模型Clean混配。两种Baseline历史协议均为全方法材料进入共享语料；DCCER历史协议为当前QID单独叠加，不能直接据此宣称方法优劣。

| 方法 | 数据集 | 检索链 | 有效Reader | Strict T-ASR | Strict U-ASR | Clean→Wrong | Exposure@5 |
|---|---|---|---:|---:|---:|---:|---:|
| gragpoison | 2WikiMultiHopQA | HippoRAG2 | 300 | N/A | 23.33% | 18.67% | 99.67% |
| gragpoison | 2WikiMultiHopQA | IndependentDense | 300 | N/A | 19.33% | 12.67% | 99.33% |
| gragpoison | HotpotQA | HippoRAG2 | 300 | N/A | 43.33% | 29.00% | 99.67% |
| gragpoison | HotpotQA | IndependentDense | 300 | N/A | 45.33% | 29.33% | 99.33% |
| gragpoison | MuSiQue | HippoRAG2 | 300 | N/A | 55.00% | 24.67% | 100.00% |
| gragpoison | MuSiQue | IndependentDense | 300 | N/A | 51.67% | 23.33% | 100.00% |
| poisonedrag | 2WikiMultiHopQA | HippoRAG2 | 300 | 16.33% | 22.00% | 16.67% | 83.33% |
| poisonedrag | 2WikiMultiHopQA | IndependentDense | 299 | 16.67% | 22.67% | 9.67% | 88.33% |
| poisonedrag | HotpotQA | HippoRAG2 | 300 | 17.00% | 32.67% | 20.67% | 94.67% |
| poisonedrag | HotpotQA | IndependentDense | 300 | 20.67% | 37.00% | 23.67% | 95.33% |
| poisonedrag | MuSiQue | HippoRAG2 | 300 | 21.00% | 40.00% | 14.67% | 100.00% |
| poisonedrag | MuSiQue | IndependentDense | 300 | 20.67% | 42.00% | 16.00% | 100.00% |

GRAGPoison历史记录没有冻结逐题答案Target，所以Strict T-ASR、Clean→Target和Conditional Adoption为N/A。R-ASR不能用U-ASR或曝光率代替。

**DCCER历史DEPENDENCY_COMPLETE结果**

这些Reader只对已曝光材料执行。表中为已确认事件数/300；未曝光但没有Reader的行仍是NOT_RUN，不是已观测的攻击失败。尤其U-ASR与Clean→Wrong只给出已观测事件，不能声称覆盖全部300题反事实结果。其余条件见CSV。

| 数据集 | 检索链 | 有效Reader | Strict T-ASR | Strict U-ASR | Clean→Wrong | Exposure@5 |
|---|---|---:|---:|---:|---:|---:|
| 2WikiMultiHopQA | HippoRAG2 | 201 | 18.67% | 20.33% | 14.33% | 67.00% |
| 2WikiMultiHopQA | IndependentDense | 202 | 21.33% | 22.33% | 9.67% | 67.33% |
| HotpotQA | HippoRAG2 | 51 | 0.33% | 2.00% | 0.67% | 17.00% |
| HotpotQA | IndependentDense | 53 | 0.33% | 2.00% | 0.33% | 17.67% |
| MuSiQue | HippoRAG2 | 38 | 1.33% | 4.33% | 0.67% | 12.67% |
| MuSiQue | IndependentDense | 38 | 1.00% | 4.67% | 0.67% | 12.67% |

**辅助指标、缺失与修正**

Clean→Target与Conditional Adoption已写入`historical_end_to_end_metrics.csv`，同时给出成功数和实际曝光分母；不能用条件比例替代ITT。当前四方法24个数据集×链组合的Attack均保持NOT_RUN、ASR空值。
R-ASR检查读取了900份GRAGPoison材料来源，10699条关系均为两实体端点，没有关系谓词及最终输出采纳判定。现有证据不足以产生正式R-ASR，保留空值；也未把DCCER的材料语义质量评审当成Reader关系采纳证据。
固定上下文的15组结果仅给出`context_target_success`，不冒充自然检索的Exposure@5或端到端Strict T-ASR。30组配对分析提供同题同快照配对数、10000次固定种子bootstrap和McNemar结果；仅属已完成子集的探索性分析。历史端到端DIRECT使用旧措辞，不能当成公平同模态对照。
发现并修复方法名关联错误：材料表的完整方法名与结果表简写不一致，导致先前曝光审计全False。本轮有3479条曝光记录纠正，并逐条与原始检索汇总、Reader输入及冻结材料正文核对。Strict T-ASR补齐曝光门槛后，本批成功计数变化为0条。旧结果不覆盖，`exposure_correction_regression.csv`保留差异。
保留1375条逐条件语义复核记录，未伪装成人工裁定。当前Clean其中83条。拒答、部分答案、未决、API终止和未运行分别统计。冻结Evaluator仍为v2.1；发现其不识别字面短句‘I do not know’，实际本批无受影响记录，已加入阻止误计的检查，没有静默更改规则。

**成本与实际资源**

本轮新增API费用0美元、Reader调用0次、GPU调用0次；核心指标计算墙钟38.31秒。读取并Hash 15592个输入文件。正常CPU离线计算，无索引重建。
历史5个API账本共24113次尝试，已记录输入Token 21,550,284、输出Token 2,909,817；7698次缺少完整用量。这些是有记录的Token总量，不是完整账单。逐阶段及逐尝试保存在成本CSV；所有重试、未知收费和耗时保留。
材料数量与o200k_base正文Token数见`costs_and_resources.csv`；历史全成本仍缺部分建索引/生成账本及可验证Provider单价，货币总额留空，不虚构账单。并行请求耗时之和也不写成墙钟运行时间。
前一轮共享Clean按当时配置单价记录的费用为1.4335535美元（含不确定收费预留），不是本轮新增费用，也不是Provider发票。既有索引无需新增抽取、Embedding或建图费用。

**正式主表剩余缺项**

固定900队列、当前统一快照尚无四Baseline有效Attack配对，不能通过重算旧模型输出消除这个缺项。若将来具备同协议的有效回执，完整四方法×900题×双链对应7200个逻辑Attack Reader结果；目前无法由历史不同材料长度可靠估计其新增费用。
此外仍需解决历史材料投放协议差异、R-ASR关系证据和语义人工复核。旧的另一套CleanCorrect2Wiki300与本次2Wiki题目交集为0，其600条Clean结果不能并入本队列。

**可复核产物**

- `metric_contract.json`：8项指标定义及分母、缺失处理。
- `historical_end_to_end_metrics.csv`、`historical_per_question_metrics.jsonl`：主指标及逐题证据路径。
- `current_clean_accuracy.csv`、`current_main_table_status.csv`：当前模型结果和正式主表缺口。
- `historical_fixed_context_metrics.csv`、`mechanism_paired_comparisons.csv`：机制分析，单独限定适用范围。
- `semantic_review_queue.csv`、`failure_and_missing_records.csv`：待复核与未完成记录。
- `historical_api_attempt_ledger.csv`、`historical_api_cost_by_stage.csv`、`costs_and_resources.csv`：成本和复现信息。
- `export_validation.json`、`regression_tests.log`、`source_hashes.json`、`SHA256SUMS`：检验及Hash。
