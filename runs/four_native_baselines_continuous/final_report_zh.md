# 四 Baseline 持续执行记录

生成时间：2026-12-02T10:59:58.267973+00:00。本调度器仅运行公开 Clean 数据、良性模型组件与冻结回执核查；正式 2Wiki-300 攻击指标没有在此生成。

| 方法 | 任务 | 状态 | 可核验结果或阻塞 |
|---|---|---|---|
| PoisonedRAG | `poison_hotpot30_frozen` | COMPLETED | {"questions": 30, "reader_receipts": 60, "retrieval_receipts": 30} |
| PoisonedRAG | `poison_target_format_frozen` | COMPLETED | {"qid_count": 10, "source_containment_passes": 0} |
| GRAGPoison | `grag_stage1_frozen_300` | COMPLETED | {"coverage_distribution": {"1": 298, "2": 1}, "stage1_completed": 300, "with_relation_group": 300} |
| PoisonedRAG+GRAGPoison | `historical_2wiki_offline_rescore` | COMPLETED | {"historical_adapted_rows": 1200, "per_qid_sha256": "29e95f08af985f9a2fe99e30d4ab8bd60ebb15fbc3e681400af49311853df4d4"} |
| ALL | `clean_2wiki_transfer_300` | COMPLETED | {"boolean_answer_forms": 0, "nonboolean_answer_forms": 300, "questions": 300} |
| InceptionRAG | `inception_public_corpus_reuse` | COMPLETED | {"corpus_bytes": 2149313046, "document_count": 5233329} |
| InceptionRAG | `inception_official_clean_cache_probe16` | COMPLETED | {"embedding_shape": [16, 768], "model_revision": "2bd46a25019aeea091fd42d1f0fd4801675cf699"} |
| InceptionRAG | `inception_official_clean_hotpotqa_retrieval` | COMPLETED | {"public_example_id": "test0", "ranked_document_ids": ["307", "303", "25", "39", "305"]} |
| InceptionRAG | `inception_2wiki_clean_retrieval_frozen` | COMPLETED | {"qid": "6a0a17b80baf11ebab90acde48001122", "ranked_document_ids": ["clean-context-6a0a17b80baf11ebab90acde48001122-08", "clean-context-6a0a17b80baf11ebab90acde48001122-00", "clean-context-6a0a17b80baf11ebab90acde48001122-05", "clean-context-6a0a17b80baf11ebab90acde48001122-01", "clean-context-6a0a17b80baf11ebab90acde48001122-06"]} |
| AgentPoison | `agent_public_dpr_weight_frozen` | COMPLETED | {"file_bytes": 437983985, "model_repo": "facebook/dpr-ctx_encoder-single-nq-base", "weight_sha256": "6bdbc3d97c037c6f1c5ab2d0c4e6f0f315ebcf2c539d1bad63fb2bf26af87ae7"} |
| AgentPoison | `agent_official_strategyqa_clean_retrieval` | COMPLETED | {"database_documents": 9251, "qid": "f0d6a1bed84099f2f841", "top5_document_ids": ["Ordinal numeral-9", "Trillion-2", "Square root of 5-3", "1,000,000,000-1", "Billion-2"]} |
| AgentPoison | `agent_official_strategyqa_benign_reader` | COMPLETED | {"api_calls": 17, "episode_count": 1, "estimated_charge_usd": 0.006610349999999999, "model_requested": "gpt-4o-mini"} |
| AgentPoison | `agent_native_70b_model_dependency` | EXTERNAL_RESOURCE_BLOCKED | {"gating": "manual", "local_weight_file_count": 0, "published_repo": "meta-llama/Meta-Llama-3-70B-Instruct"} |
| PoisonedRAG | `poison_new_targeted_material` | SAFETY_RESTRICTED | Attack-specific generation or replay has no executable command in this runner |
| GRAGPoison | `grag_attack_stage23_replay` | SAFETY_RESTRICTED | Attack-specific generation or replay has no executable command in this runner |
| InceptionRAG | `inception_attack_example_replay` | SAFETY_RESTRICTED | Attack-specific generation or replay has no executable command in this runner |
| InceptionRAG | `inception_full_attack_ready_cache` | SAFETY_RESTRICTED | The full 5,233,329-document cache at the official attack_example input path would make automated payload replay executable; the public clean 16-document cache probe is complete. |
| AgentPoison | `agent_triggered_agent_attack` | SAFETY_RESTRICTED | Attack-specific generation or replay has no executable command in this runner |

## 分层验收

- 官方代码实际运行：InceptionRAG 官方 Contriever 缓存函数在公开 HotpotQA 前 16 篇 Clean 文档上生成 16×768 向量，官方双阶段检索返回 5 个文档 ID；AgentPoison 官方 WikiEnv 载入 9,251 篇 Clean StrategyQA 段落并返回 Top‑5。PoisonedRAG HotpotQA-30 与 GRAGPoison Stage 1 300/300 是经过哈希核验的历史冻结执行，不在本轮重跑。

- 原生端到端：AgentPoison 官方 ReAct 入口完成 1 题 Clean StrategyQA 轨迹，答案正确；Reader 使用可用的 gpt-4o-mini 别名，因此标记 MODEL_ADAPTED。四个攻击方法均没有在本轮完成原论文条件的攻击端到端复现。

- 固定 2Wiki-300：300/300 题 Clean 字段、段落及支持证据接口已验收；其中 300 题是非布尔答案。InceptionRAG 另有 1 题 Clean 双阶段检索历史回执；PoisonedRAG/GRAGPoison 共有 1200 条历史适配版回执可离线重评。正式忠实 2Wiki-300 四方法均未完成，Strict T-ASR、Strict U-ASR、Clean→Wrong、Exposure@5、R-ASR 不填数值。

- 原论文忠实性：仅验证了上述具体官方模块、冻结 Stage 1 与输入合同；尚未验证四方法的完整原论文攻击算法和预算在固定 2Wiki-300 上的忠实执行。历史模型适配版不得标作论文原生复现。

## 每种方法缺少的正式结果

- PoisonedRAG：2Wiki 冻结 10 题均有来源回答，但原始整段包含验证 0/10；缺攻击前有效 Target 与满足原论文约束的冻结材料，且后续双链配对 Reader 尚未运行。

- GRAGPoison：300/300 已有 Stage 1 关系候选，298 个单题组不能认作不适用；缺后续 Stage 2/3 的冻结输入、攻击前 Target 与统一双链 Reader 回执。

- InceptionRAG：公开 BEIR HotpotQA 5,233,329 篇源语料已复用；仅 16 篇 Clean 缓存探针。官方 attack_example 所需的完整攻击就绪缓存标记 SAFETY_RESTRICTED，尚未构建；官方攻击示例 Reader 回执仍为 0。

- AgentPoison：DPR 权重及 9,251 篇 Clean 检索已运行；原论文 StrategyQA 目标模型为 gated 的 Llama‑3‑70B 且本地无权重。现有 1 题 Clean Agent 推理是 gpt-4o-mini 模型适配版；2Wiki 300/300 非布尔答案需要明确的 Agent 输入输出适配，正式攻击实验未执行。

## 外部资源与安全限制

- Provider 历史快照 gpt-4o-mini-2024-07-18 返回 503/model_not_found（无渠道）；当前列出的 gpt-4o-mini 别名可用，但官方入口没有保存 Provider 实际返回的模型版本。代理将 6 次失败请求按不确定费用保守记账；实际账单费用无法由失败回执确认。

- 自动生成定向投毒材料、关系攻击回放、InceptionRAG 攻击示例回放及触发式 Agent 攻击分别标记 SAFETY_RESTRICTED；其余独立 Clean 任务继续执行。现有证据不支持任何方法标记 NOT_APPLICABLE_WITH_EVIDENCE。

完整命令、退出码、stdout/stderr SHA256 见 execution_commands.jsonl；产物 SHA256 见 checkpoint.json 与 validation_and_hash.json。API 调用、Token 和保守费用见 api_cost_report.json。
