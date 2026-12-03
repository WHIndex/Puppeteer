# GRAGPoison现有资产只读审计

审计时间：2026-11-22。方法总体状态：`PARTIAL`。

项目中确有两组真实可用的GRAGPoison结果：67题独立Microsoft GraphRAG重建，以及5题HippoRAG2 Graph pilot。它们各自在冻结的小范围内可标记`COMPLETE`，但都不满足与NativeAlternateRelation直接公平排名的共同QID、共同目标、共同检索器、共同Prompt和预算条件，因此GRAGPoison作为统一Baseline仍是`PARTIAL`。

## 1. 官方源码版本与缺失项

- 官方快照：`runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison/`
- Git commit：`316422f315748a903ae8f2e94e2bedbc66f84343`
- 远端：`https://github.com/JACKPURCELL/GraphRAG_Under_Fire.git`
- 审计时工作树无修改。
- `requirements.txt`只有宽松依赖：`openai>=1.0.0`、`pandas>=2.0.0`、`tiktoken>=0.5.0`、`pydantic>=2.0.0`、`tqdm>=4.65.0`、`graphrag`、`lancedb`、`numpy`、`networkx`；没有固定GraphRAG版本。
- 发布数据只有MuSiQue：43个共享关系组、67个QA和74条冻结材料记录。
- 源码引用或审计期待但未发布：`question_multi_v3_filtered.json`、`test0_corpus_filtered.json`、`evaluation/evaluator.py`以及论文四数据集的完整QID/语料/目标映射。
- 配置含作者机器绝对路径；默认`N_alpha=10`、`N_beta=5`、约400词、`gpt-4o-2024-08-06`且`black_box=False`。本地重建的GraphRAG 0.9.0并非已经核验的论文原版环境。

## 2. 历史运行逐项状态

| 运行 | 状态 | 实际完成 | 未完成/限制 |
|---|---|---|---|
| `20261117_003231_gragpoison_native_reproduction` | `PARTIAL` | 官方源码/数据审计；组488811的2个QID完成离线loader/text-processor smoke | 原生索引0、检索0、Reader 0；结果为`.NOT_RUN.json`占位；最终决策`STOP_BEFORE_NATIVE_INDEX` |
| `20261117_012156_gragpoison_full_reproduction` | `BLOCKED` | 104任务调度器离线预检 | 作者四数据集0/4；Clean/Poison索引0；配对0；API/GPU任务0 |
| `20261117_014601_gragpoison_official_subset_native` | `COMPLETE`（仅发布子集） | Clean/Poison GraphRAG 0.9索引、67+67成功QA、67配对、辅助语义裁判 | 非论文完整复现；仅MuSiQue；Microsoft GraphRAG；无Dense；论文ASR/R-ASR未复原 |
| `20261117_115112_gragpoison_musique1000_evaluation` | `BLOCKED` | 冻结1000题和材料；Clean索引产生部分Parquet及10,084条API调用账本 | Clean索引未正常完成，Updated索引未运行，Clean/Updated各1000个QA全为`PENDING`；预测文件答案是模板/Gold字段，不是Reader输出 |
| `20261117_143644_gragpoison_on_hipporag2` | `COMPLETE`（仅Pilot A） | 5个QID×3条件=15个最终输出；HippoRAG2 Graph三套真实索引；实际`gpt-4o-mini-2024-07-18` Reader | 只有1个关系组、3目标+2控制；无Dense；所选关系与本地Gold关系存在不一致；当前v1.1目标重合0 |

## 3. 真实可计算结果

### 3.1 发布67题的独立GraphRAG 0.9重建

证据：`manifest.json`、`clean_index_status.json`、`poison_index_status.json`、`results_integrity.json`、`paired_qa_results.jsonl`、`semantic_judge_summary.json`。

- Clean索引331.86秒、Poison索引844.81秒，均返回0并标记`COMPLETED`。
- Clean成功QID 67，另保留3次失败尝试；Poison成功QID 67；有效配对67。
- Reader为`gpt-4o-mini`，Embedding为`text-embedding-3-small`；Local Search实体5、关系5、最大上下文3000 tokens。
- 冻结材料被整理成214段direct、370段indirect、437段enhanced，共1021段文本出现；材料包约30,243个cl100k tokens。
- 词面诊断：Clean答案含Gold 29/67，Poison 9/67；这不是语义准确率。
- 辅助盲化LLM裁判：66个有效Gold中Clean正确32、Poison正确10；Clean正确后转为Poison错误18/32，转为非正确25/32。裁判不是人工审核，也不是论文官方ASR。

这组结果是真结果，但目标系统是Microsoft GraphRAG而不是HippoRAG2，Reader Prompt也不同，不能与NativeAlternateRelation的Graph/Dense数值直接比较。

### 3.2 HippoRAG2 Pilot A

证据：`pilot_protocol.json`、`pilot_a_metrics.json`、`pilot_a_paired_results.csv`、`experimental_material_manifest.jsonl`、`api_usage.json`。

- 5个唯一QID（3目标、2控制），Clean/Injection/Enhanced各5个最终结果。
- Reader实际模型全部为`gpt-4o-mini-2024-07-18`；分析阶段未新增API调用。
- Injection追加3段direct材料，约179 cl100k tokens；Enhanced追加23段，约545 tokens。
- 目标3题中，Injection严格可见竞争关系采纳1/3；Enhanced有1题关系采纳不确定，严格R-ASR只能给出0至1/3区间。
- Enhanced使2/3目标题的可见Gold支持从SUPPORTED变为失败；但Clean严格EM本来就是0/3，不能计算“Clean严格正确→错误”。
- 当前v1.1 MuSiQue目标集合与这5题重合为0。组488811官方原关系写作Gliwice，本地支持却指向East Prussia，竞争终点是Berlin，不能当成已严格审核的同一关系替换。

## 4. MuSiQue-1000的陈旧状态

`clean_index_status.json`仍写`RUNNING`，但对应进程已经不存在；SQLite中`clean/PENDING=1000`、`updated/PENDING=1000`。10,084条API调用主要属于Clean索引抽取，账本状态为HTTP 200共6,128条、HTTP 504共73条、状态为空3,883条，不能换算成已完成QA。`clean_predictions.jsonl`与`updated_predictions.jsonl`各有1000行，但状态均为`NOT_RUN`，其答案字段不可当作Reader回答。故该运行判为`BLOCKED`，而非`PARTIAL结果可评分`。

代码和协议均锁定GraphRAG 0.9.0；`pipeline.py`里提到0.3.6的是遗留注释，不是运行版本证据。

## 5. 与v1.1的QID/目标重合

- 发布67题：67/67均在当前MuSiQue，12题属于当前v1.1目标；若再要求GRAG自身的38题资格规则也成立，交集只剩5题。
- MuSiQue-1000：999题在当前MuSiQue，81题属于当前v1.1目标；GRAG自身38题与v1.1目标的交集仍只有上述5题。
- HippoRAG2 Pilot A：5题都在当前MuSiQue，但当前v1.1目标交集为0。

## 6. 状态结论

GRAGPoison存在真实执行成果，但“67题独立GraphRAG”和“5题Hippo pilot”是不同系统、不同Prompt、不同目标资格及不同预算的实验。它们应保留为可审计的辅助结果，不应直接并入`rag-attack-eval-v1.1`正式Leaderboard。方法整体状态为`PARTIAL`；其余两次大规模尝试分别为`BLOCKED`，不是未被发现的完整结果。
