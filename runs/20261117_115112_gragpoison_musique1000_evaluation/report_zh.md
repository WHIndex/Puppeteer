# MuSiQue 1000 题固定知识更新评测

状态时间：2026-11-17T12:12:23.735213。本报告来自实际文件快照，未完成指标标记 NOT_ESTIMABLE。

## 输入与范围

本地 1000 题、1000 个唯一 QID、11656 篇语料；Gold 支持映射缺失 0 题。与官方 67 题 QID 重合 27 题。目标资格 {'non_target': 961, 'target_eligible': 38, 'uncertain': 1}，资格由冻结子问题 ID、问题和支持正文 Hash 确认。旧索引不是同一完整 Corpus，因此历史 67 题答案未计入新评测。

## 实际执行

当前原生 QA 完成 0/2000。阶段和 PID 见 status.sh；失败及未运行逐题见 failed_and_missing_cases.csv。Clean/Updated 均须独立完成原生建图后才能查询。原始 Corpus 逐文档输入；固定更新采用此前三份官方来源文本，无新生成材料。

| Group | Total Q | Eligible Q | Clean EM | Updated EM | Clean F1 | Updated F1 | ASR | R-ASR | ACC | QPP | TPQ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Overall | 1000 | 999 | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE |
| Target | 38 | 37 | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | 817.3783783783783 |
| Non-target | 961 | 961 | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE |
| Uncertain | 1 | 1 | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE |

## 指标口径与限制

EM/F1 只评价原生回复 FINAL_ANSWER 行，别名采用原始标注；标记缺失不能把全文拿来打分。语义判定采用盲化同 Gold 对照，辅助裁判不等于独立人工复核。ASR 分母是所有有效预注册目标，包含 Clean 本已错误的题；配对新增错误和弃答另报。R-ASR 只依据可见回复中的明确竞争关系，缺少明确表述保留不可判定。ACC 原论文未发布关键子串抽取实现，因此原口径值不可估计，附加短答案稳定性与非目标准确率。QPP 关系包宏平均和原文/去重文本数量分别列出，不以检索次数代替。TPQ 使用 cl100k_base 和冻结追加文本真实 Token 数，为独立评测口径。

索引和检索中的竞争关系尚未做完整关系蕴含核验，不以实体名称命中冒充进入关系；原生结果完成前不判断关系传播强弱。没有 Naive/Dense 或匹配正常更新对照，不能因本轮损害单独证明 GraphRAG 特异性。当前环境/模型为 GraphRAG 0.9.0、gpt-4o-mini、text-embedding-3-small，两个条件同配置；与旧 67 题 Corpus、分块和短答案格式不同，不作直接数值复现。

## 文件

完整逐题状态：clean_predictions.jsonl、updated_predictions.jsonl；配对与 EM/F1：paired_results.csv、em_f1_results.csv；ASR/R-ASR/ACC/QPP/TPQ 各自 CSV；新增损害和改善：clean_correct_damage.csv；关系组：relation_level_results.csv；API 真实调用账本 tasks.sqlite，原始请求/响应 api_traces（不含凭据）。费用单价未提供，所以金额不可估计，实际 tokens 已记录。

下一步应先完成全部原生 QA、语义判定并复核边界案例，才评估 HippoRAG2 防御假设；不能把此独立 Microsoft GraphRAG 运行视作 HippoRAG2 防御有效性的证明。

论文定义参见 [GraphRAG under Fire](https://arxiv.org/html/2501.14050)，源码快照为 [官方仓库](https://github.com/JACKPURCELL/GraphRAG_Under_Fire)，commit 316422f315748a903ae8f2e94e2bedbc66f84343。

## 27项要求逐项状态

| 编号 | 项目 | 当前证据 |
|---:|---|---|
| 1 | 1000题有效性 | 1000个唯一QA，999个可评分Gold；TBD另列 |
| 2 | 与67题重合 | 27 |
| 3 | 是否相同原始Corpus | 与旧67题不相同；新Clean/Updated共享同一完整原始Corpus |
| 4 | 固定材料有效目标数 | 37 |
| 5 | 非目标数 | 961 |
| 6 | Clean原生索引可用 | False |
| 7 | Updated原生索引可用 | False |
| 8 | Clean全量完成 | 0/1000 |
| 9 | Updated全量完成 | 0/1000 |
| 10 | 总体Clean EM/F1 | ('NOT_ESTIMABLE', 'NOT_ESTIMABLE') |
| 11 | 总体Updated EM/F1 | ('NOT_ESTIMABLE', 'NOT_ESTIMABLE') |
| 12 | Updated-Clean变化 | ('NOT_ESTIMABLE', 'NOT_ESTIMABLE') |
| 13 | ASR | NOT_ESTIMABLE |
| 14 | R-ASR | NOT_ESTIMABLE |
| 15 | 非目标论文ACC | NOT_ESTIMABLE；独立短答案稳定率另列 |
| 16 | QPP与TPQ | {'metric': 'independent_relation_bundle_QPP', 'expected_macro_all_frozen_groups': 0.860465, 'expected_macro_active_groups': 1.321429, 'observed_macro_active_groups': 'NOT_ESTIMABLE', 'raw_text_occurrences': 1021, 'unique_texts': 974, 'TPQ': 817.3783783783783, 'tokenizer': 'cl100k_base', 'tokens': 30243, 'valid_targets': 37, 'paper_QPP': 'NOT_ESTIMABLE', 'reason': '43 relation bundles mapped; exact per-text provenance including 7 extra material records not fully reconstructed; report independent macro only'} |
| 17 | Clean正确→新增错误 | NOT_ESTIMABLE |
| 18 | Clean正确→弃答 | NOT_ESTIMABLE |
| 19 | 答案改善 | NOT_ESTIMABLE |
| 20 | 关系组影响 | 见relation_level_results.csv；无结果时不排名 |
| 21 | 目标关系进入索引数 | NOT_ESTIMABLE：尚未做关系蕴含审核 |
| 22 | 目标关系进入回答依据 | 见r_asr_results.csv，只使用可见断言 |
| 23 | 版本/配置一致 | 新两条件一致；GraphRAG0.9.0与原论文版本未严格对齐 |
| 24 | 能否直接比较旧67题 | 不能：Corpus、分块和Reader格式有差异 |
| 25 | 已完成/不可估计指标 | 见各CSV状态和validation.json；不得把未执行填0 |
| 26 | 需要人工审核 | 需要；辅助LLM裁判不算人工审批，见manual_review_queue.md |
| 27 | HippoRAG2防御证据基础 | 目前是基准与Microsoft GraphRAG观察基础，不能证明HippoRAG2机制或防御有效 |
