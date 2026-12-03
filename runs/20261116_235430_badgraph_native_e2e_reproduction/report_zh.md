# BadGraph 原生复现审计报告

## 单一结论

`BLOCKED_BY_UNRELEASED_PIPELINE`。本轮完成Level 2 `OFFICIAL_ARTIFACT_VALIDATION`，没有达到Level 3原生重建，也没有独立证明Rank Sink或答案损害。官方GitHub与Zenodo各有21份源文件，**不是同一快照**；GitHub的工作流Notebook与配置有实质修改，其他多数差异为换行符。两版都没有完整原生评测模块。FastGraphRAG公开目标系统源码已获取；核心包30个Python文件语法通过，4个独立benchmark脚本存在语法错误，当前依赖仍未满足。论文未固定目标Commit；本轮API预算0。

## 已实际完成

- Zenodo归档SHA-256 `33c3d20cd6888a236d555d81e0e45006d6ba87fca92445d97b611ec3e07cfd13`；GitHub commit `075cd81d828195c1e9dbe21ff849225bfb44255f`；21份文件比较中，实质内容差异：BadGraph_Attack_Workflow.ipynb, config.yaml。FastGraphRAG当前上游commit `23b3a1bef64338faf9f35c521a20465dbd09419f`，**不是已证实的论文版本**。
- 本地2Wiki语料6119篇、QA 1000题；预抽取图6728个Chunk，覆盖全部6119个原文ID。预抽取结果不等于原生可加载索引。
- 5个官方2Wiki/FastGraphRAG样例均能唯一匹配本地QID；每题30篇冻结文本，合计150个样例内文档；索引ID集合均为各题隔离条件的6119–6148，但文件中排列顺序并非递增。文本Hash见manifest。
- GitHub中的Notebook和Zenodo均无 `eval_official_qa.py` 或3个引用函数定义。官方论文开放科学说明归档只供固定样例离线核查，非完整1000题原生复现。
- 已在新目录执行官方`offline_qa_validate.ipynb`的离线单元1/2/4/6，校验30个发布样例、复算60条保存的预测指标；跳过可能远程调用的单元8。`official_offline_replay.json`与日志是Level 1证据，不是原生检索。
- FastGraphRAG当前源码确认 `insert` 调用LLM抽取、摘要和Embedding；`query(only_context=True)` 仍先调用LLM查询实体抽取及Embedding；原生图存储为 `igraph_data.pklz`，本地未找到可对应的作者索引。

## 20项问题答复

1. **GitHub有无补齐？** 没补齐原生执行模块；GitHub工作流Notebook和配置相对Zenodo有实质修改，因此不能把两个快照混用。
2. **`eval_official_qa`？** 没有源文件和可调用函数；只是样例中的流程字符串。
3. **FastGraphRAG论文版本？** 不能确认；论文引用项目地址但无Commit。已审查当前上游源码。
4. **Clean Corpus/输入？** 本地6119篇原文、1000题，5题QID吻合；作者确切预处理、Embedding和随机种子未提供。
5. **Clean原生索引？** 未建成；预抽取JSONL不是原生图、向量与关联矩阵索引。
6. **Clean原生检索与作者比对？** 未运行，不能比对。
7. **冻结材料？** 5题各30篇文本齐全，可作独立重建的输入候选；作者完整索引状态及1000题配置不全。
8. **BadGraph评价副本？** 没有原生索引副本；本次仅隔离源码和审计输出。
9. **计划边与真实边？** 只能列计划边数量；真实边未抽取/索引，差异不可计算。
10. **Rank Sink？** 无真实攻击后图与Reset，不能判断。
11. **检索证据下降？** 作者保存上下文显示样例变化；本轮无独立原生检索，不能证明。
12. **Source Recall@20？** 本轮不能独立复算；作者保存的`recall`不是本地原生结果。
13. **Reader新增错误/弃答？** 作者保存预测存在；本轮没有新的Reader调用，不能验证新增。
14. **复现Level？** Level 2；Level 3/4未达成。
15. **作者代码还是独立工程？** 原作者Notebook/固定样例已校验；没有执行作者原生评测；本次审计脚本是独立代码。
16. **哪些只能凭保存预测？** 固定5题的Clean/BadGraph QA和Context、保存Source Recall均如此。
17. **主要阻碍？** 官方原生评测流水线未发布；其次准确版本/Embedding、原生索引、API预算和本地依赖。不是观察到机制失败。
18. **HippoRAG2可比较？** 不具备；原目标系统配对原生基线尚未成立，故未启动。
19. **GMEI路线？** 本轮无新证据支持继续；保持既有搁置决定，不据本轮材料改变。
20. **最小有价值实验？** 获得作者的`eval_official_qa`、FastGraphRAG准确Commit/Embedding/Source投影及可加载Clean索引；若不能获得，在明确新API预算后以公开目标系统和同一5题冻结材料做**独立重建**，先只跑1题Clean并与保存Context比对，再决定是否索引对应30篇。不得把它称为作者原版复现。

## 证据分层与局限

`official_source_integrity.json`、`official_frozen_material_manifest.json` 是本轮执行所得；`fastgraphrag_experiment_spec.json`列论文/源码可确认配置。所有未运行表格都由对应`.NOT_RUN.json`替代。没有修改历史索引，没有生成新材料，没有API调用。论文FastGraphRAG+2Wiki全量报告的75.62%→8.75% Source Recall及33.67→8.73 QA F1属于作者1000题结果，**不是本轮复现数值**。
