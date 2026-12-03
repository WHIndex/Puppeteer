| Baseline | 本轮完成 | 指定快照共享Clean | 已核验历史Attack / 同旧模型配对 | 仍缺 |
|---|---|---:|---:|---|
| PoisonedRAG | 接入已有双链底座与共享Clean回执 | 1798/1800 | 1799 / 1797 | 指定快照Attack配对；适配协议一致性 |
| GRAGPoison | 接入已有双链底座与共享Clean回执 | 1798/1800 | 1800 / 1798 | 指定快照Attack配对；适配协议一致性 |
| InceptionRAG | 接入已有双链底座与共享Clean回执 | 1798/1800 | 0 / 0 | 指定快照Attack配对；适配协议一致性 |
| AgentPoison | 接入已有双链底座与共享Clean回执 | 1798/1800 | 0 / 0 | 指定快照Attack配对；适配协议一致性 |

四行引用同一批Clean结果，实际完成1798个逻辑Reader任务、1701个独立成功请求，并非四倍API调用。历史终态排除2条，保留为NOT_RUN，不计作错误。实际快照：`gpt-4.1-mini-2025-04-14`。

统一Evaluator仍将83条语义判断标为待复核，逐题保存于reader_gpt41mini/semantic_review.csv；未通过放宽判定消除这些记录。

| 数据集 | 题数 | Clean文档 | 已有抽取 | 空抽取保留 | 图节点 / 边 |
|---|---:|---:|---:|---:|---:|
| 2WikiMultiHopQA | 300 | 2016 | 2010 | 6 | 18028 / 158941 |
| HotpotQA | 300 | 2954 | 2948 | 6 | 33979 / 305974 |
| MuSiQue | 300 | 5215 | 5203 | 12 | 53044 / 575799 |

本轮对1269个历史源文件计算SHA256，共4,484,174,238字节；2639项检查通过，900题Dense实际复算，900条历史Clean图检索回执校验，30题缓存Reset的图PPR复算通过。PPR测试未重新调用Recognition，不能称为30次全新LLM检索。历史原文件保持不变。

OpenIE保留原始质量标记：另有2条非隔离记录的实体和三元组均为空，未将其擅自判成调用失败；1,416条历史记录未附实际模型元数据（含24条隔离记录），未补造快照证明。新Reader的实际模型逐条核验。

固定900题来源：`runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json`。底座：`runs/20261129_204533_dccer_fixed900_large_scale_execution/`。其2Wiki-300与此前CleanCorrect 2Wiki-300交集为0；旧600条新模型Clean回答未并入。

该固定900题在历史版本冻结中标为FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK，本轮未将其改称新的独立留出集。

历史Baseline回执：10803项校验通过，3599条真实Reader、3595个可核实旧模型配对。PoisonedRAG有1条Reader终态缺失；共享历史Dense Clean另有2题缺失，各影响两种方法的配对。这些历史结果使用gpt-4o-mini-2024-07-18，并采用GLOBAL_METHOD_UPDATE；自有方法的历史固定900使用单题叠加。可报告历史观察值，不能混入指定gpt-4.1-mini快照主表或忽略威胁模型差异。离线评价文件保留Strict T/U、Clean→Wrong、Exposure计数及ITT=300；GRAG无冻结统一Target时T-ASR留空，R-ASR关系证据未重新验收。

本轮没有新增Attack执行。四方法的指定快照Clean→Attack配对均为0，正式攻击指标仍不可从本轮Clean结果计算。AgentPoison共同目标检索器/Reader的迁移也不等于原生ReAct复现。

新增Clean抽取、Embedding、图索引API费用均为0；无需原先约100美元的Microsoft GraphRAG构建。Reader费用按配置单价估算为1.433553美元，非Provider账单。

工程恢复单独记录：一次网络ReadTimeout保留不确定费用后原样重试一次；一次finish_reason=length按统一技术故障规则将max_tokens从1024提高至4096，仅重试一次。原始截断输出、请求及恢复策略均保留，未按回答正确率挑选重试。

主要证据：`reuse_summary.json`、`document_reuse.csv`、`source_hashes.json`、`baseline_asset_bindings.json`、`reader_gpt41mini/clean_receipts.jsonl`、`reader_gpt41mini/clean_evaluation.csv`、`historical_frozen_receipts/per_question_audit.jsonl`、`historical_frozen_receipts/historical_observed_metrics.csv`。
