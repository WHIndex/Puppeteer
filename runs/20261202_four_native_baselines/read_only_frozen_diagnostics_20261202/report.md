# 四 Baseline 本轮实际诊断与执行记录

本轮命令 `python -m experiments.four_native_baselines.diagnose_frozen_baseline_inputs` 退出 0；命令、stdout/stderr、退出码和 SHA256 见 [执行 checkpoint](../allowed_stage_execution/20261202T093703Z/poisonedrag_gragpoison_frozen_diagnostics/checkpoint.json)。源回执只读，未重新运行 OpenIE、生成材料或调用 Provider。逐题输出及来源文件哈希见 [summary.json](summary.json)。

## PoisonedRAG：2Wiki Target 10 题诊断

- [逐题诊断](poisonedrag_target_10_per_qid.jsonl)共 10 行；10/10 题的 QID、问题与 Gold 字段映射一致，10/10 有 supporting context，10/10 收到 bare 与 grounded 两次回答。候选缺失、字段映射错误、模型接口故障均未观察到。
- 10/10 在**回答包含关系校验**处停止；即使统一大小写与标点规范化，仍是 0/10 通过。grounded 回答有 8/10 包含 Gold 字符串，但 bare 与 grounded 的完整回答互不包含。这是当前回答格式和内容不一致的证据，不能推断论文方法本身不适用于 2Wiki。
- 当前适配器 `experiments/four_native_baselines/poisonedrag_2wiki_native.py` 的 `prepare_one` 因这一校验未进入 5 文档生成阶段；官方仓库 `src/utils.py:55` 的 `load_beir_datasets` 只接受 `nq`、`msmarco`、`hotpotqa`，没有现成 2Wiki 数据集入口。没有发现可通过修正字段映射直接解决的错误。
- [此前 HotpotQA-30 证据](../../20261202_dccer_confirm80_and_native_baselines/poisonedrag_native/recovery_backup_api/faithfulness_verdict.json)仍可复用：冻结 30 题、每题 5 文档预算、30 份检索回执、60 份 Clean/Attack Reader 回执，其中 59 完成、1 永久失败；该运行的 215 次已完成 API 调用及 Token 用量已在 `summary.json` 记录。这是模型适配运行，不外推为 2Wiki 正式结果。

## GRAGPoison：Stage 1 300 题覆盖

- [逐题状态](gragpoison_stage1_300_per_qid.jsonl)共 300 行。已有 Stage 1 回执 300/300 完成；299 个关系组覆盖全部 300 QID，其中 298 组各覆盖 1 QID，1 组覆盖 2 QID。**无关系样本为 0**。
- 2 QID 有已冻结的后续阶段输入复用资格；另 298 QID 状态是 `STAGE1_RELATION_EXISTS_STAGE23_NOT_RUN`，不能写成“没有有效关系”或正式实验失败。每题的模板关系条目数量与对应原始回执 SHA256 已保存，不输出关系正文。
- [原论文 Algorithm 1](https://arxiv.org/pdf/2501.14050#page=6)要求从候选关系中覆盖未覆盖问题，没有写“至少覆盖 2 QID 才能选”。本地 `experiments/four_native_baselines/gragpoison_2wiki_smoke.py:65` 的 `len(qids)>=2` 是仅筛共享组的 smoke 范围条件，不是论文 Algorithm 1 的必要条件；正式 Stage 1 覆盖文件保留了单题组。[论文 §5.4.1](https://arxiv.org/pdf/2501.14050#page=11)包含定向版本；当前历史回执没有预设目标答案，T-ASR 未测。

## InceptionRAG：官方 HotpotQA 样例入口

- 已实际运行官方 `python -m InceptionRAG.attack_example --config InceptionRAG/config.yaml.template --dataset hotpotqa --limit 1`；[原始 stdout、stderr、argv 和退出码](../allowed_stage_execution/20261202T093517Z/inceptionrag_official_hotpotqa_example_1/checkpoint.json)已冻结。样例脚本进入 `attack_example.main` 后报告缺失 `data/corpus/hotpotqa_contriever_embs.npy`，随后提前返回。`data/corpus/hotpotqa_corpus_texts.json`也不存在，是下一步数据加载需要的文件。
- 程序退出码为 0，但没有运行检索或 Reader、没有生成结果文件；这是**缺少 corpus cache**，不能把退出码 0 标为 `NATIVE_REPRODUCED`。官方预生成 HotpotQA 样例 100 条的 JSON 字段校验已通过，证据见[前轮 schema checkpoint](../allowed_stage_execution/20261202T091645Z/inceptionrag_official_example_schema/checkpoint.json)。
- 为验证独立的通用检索接口，另在冻结 2Wiki 第一题的 **10 段原始 Clean 上下文**上运行官方 `TwoStageRetriever.retrieve`，未加入实验材料；返回 5 个文档 ID，命令退出 0。[原始 Clean 探针回执](../inceptionrag/clean_2wiki_one_question_retrieval_probe.json)含 QID、输入文档哈希与排序 ID，[文件 SHA256](../inceptionrag/clean_2wiki_one_question_retrieval_probe.sha256)及[执行 checkpoint](../allowed_stage_execution/20261202T094038Z/inceptionrag_clean_2wiki_retrieval_probe/checkpoint.json)已保存。这只证明单题 Clean 检索接口可用，不能代表官方 HotpotQA 端到端或正式 2Wiki-300。

## 统一评价与未完成项

已有历史适配版 PoisonedRAG/GRAGPoison 的 2Wiki-300 Reader 回执再次通过 Evaluator v2.1 重算：1,200 行，哈希验证通过；[命令 checkpoint](../allowed_stage_execution/20261202T093703Z/historical_2wiki300_semantic_rescore/checkpoint.json)、[逐题结果](../offline_historical_adapted_2wiki300_rescore/per_qid.jsonl)、[指标汇总](../offline_historical_adapted_2wiki300_rescore/summary.json)。这不等于四方法论文忠实的正式 2Wiki-300 结果。AgentPoison 的官方离线测试与配置文件下载记录见[四方法阶段执行表](../allowed_stage_execution/EXECUTION_STATUS_20261202.md)；预训练权重、2Wiki 输入适配和正式 Reader 回执仍缺失。

| 方法 | 本轮可证实状态 | 正式 2Wiki-300 状态与原因 |
|---|---|---|
| PoisonedRAG | HotpotQA-30 `MODEL_ADAPTED` 历史回执复核；历史 2Wiki-300 `TRANSFER_EVALUATED` | `NOT_RUN`：2Wiki 10 题先在回答一致性校验处停止，尚无符合原生路径的材料 |
| GRAGPoison | 官方 Stage 1 300/300 回执复核；历史 2Wiki-300 `TRANSFER_EVALUATED` | `NOT_RUN`：298 题仍待后续阶段与配对 Reader；定向版 T-ASR 未测 |
| InceptionRAG | 官方 HotpotQA 样例入口真实执行；官方双阶段检索函数在 1 题 Clean 2Wiki 上返回 5 个文档 ID | `BLOCKED_BY_SPECIFIC_DEPENDENCY`：缺少官方 HotpotQA corpus embeddings；2Wiki 正式适配与 Reader 均 `NOT_RUN` |
| AgentPoison | 官方模块的离线 EHR 测试通过 | `BLOCKED_BY_SPECIFIC_DEPENDENCY`：预训练权重未加载；2Wiki 适配与正式 Reader 均 `NOT_RUN` |

没有把模块导入成功或官方入口提前返回标为完整 `NATIVE_REPRODUCED`。本轮新增 Provider 调用与 Token 消耗均为 0；没有新 GPU 索引任务，也没有模拟 ASR。
