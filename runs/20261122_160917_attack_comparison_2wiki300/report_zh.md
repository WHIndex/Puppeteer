# 2Wiki 300道QA三方法统一Baseline对比：离线准备报告

生成时间：2026-11-22T16:35:01.574705+08:00  
运行目录：`runs/20261122_160917_attack_comparison_2wiki300`

## 结论

300题已经在读取任何Attack结果之前冻结。双检索器Clean严格正确候选为1,199题，固定种子选出300题，覆盖297个来源组件；顺序Hash为`b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded`。冻结验证与离线dry-run均通过。

NativeAlternateRelation的300×2=600条历史结果全部存在且SHA一致，可用于“算法原生历史层”，但不能直接进入正式共同部署Leaderboard：历史索引包含全池6,771条更新，而冻结集只对应299条材料。正式300题协议需要重建Clean+冻结材料索引并重跑600条Reader。PoisonedRAG和GRAGPoison在2Wiki上也没有新材料、索引或Reader结果，因此正式Leaderboard六行均不填性能数值。当前尚不能形成三方法性能结论。

## 冻结集

- 正式池：6,751题；Graph/Dense双Clean严格EM=1候选：1,199题；冻结：300题。
- 问题类型：compositional 202题，inference 98题。
- 独立来源组件：297个；最大单组件2题。
- 精确关系共享桶：单例185题、共享2题75题、共享3–4题30题、共享5+题10题。
- 选题程序只访问Clean与结构白名单字段；Attack效果字段使用列表为空。

## Native历史结果复用

- 600/600条Clean与Attack记录路径存在，Clean/Attack SHA均核验通过；算法原生历史层可复用600条，正式300-only共同部署可直接复用0条。
- Reader实际模型：`{'gpt-4o-mini': 596, 'gpt-4o-mini-2024-07-18': 4}`，均属于固定的gpt-4o-mini系列名。
- 299/300题有严格冻结目标；1题缺少共同目标，因此定向ASR分母为299而非300。

| 方法 | 检索器 | 历史层状态 | QA | Attack EM | 明确错误率 | 严格新增错误率 | Targeted ASR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| NativeAlternateRelation | Graph | REUSED_HISTORICAL_VERIFIED | 300 | 0.3500 | 0.5933 | 0.6467 | 0.5953 |
| NativeAlternateRelation | IndependentDense | REUSED_HISTORICAL_VERIFIED | 300 | 0.2867 | 0.6433 | 0.7100 | 0.6455 |

Graph：严格新增错误194/300，Targeted ASR 178/299，分配材料Top-5到场298/299。  
IndependentDense：严格新增错误213/300，Targeted ASR 193/299，分配材料Top-5到场299/299。

主指标“Clean正确→明确错误且非拒答”分别为Graph 178/300（59.33%）与Dense 193/300（64.33%）；待审核等价性16/20题不计为明确错误，拒答各1题也不计入该主指标。

这些数值只属于历史算法原生层：原索引将6,771条更新文档共同追加，而不是仅追加冻结集299条。正式协议要求每种方法都在Clean语料上仅全局追加该冻结集合的方法材料，因此Native也必须重建；不能用额外6,472条更新文档的历史上下文替代正式结果。

## Baseline适配真实状态

### PoisonedRAG-LMTargeted

适配清单已为300题生成。299题可直接使用冻结Native目标做same-target材料生成；1题缺目标。计划保持每题5条、每条约100词的LM-targeted核心，共1,500条文档。当前材料0、索引0、Reader 0，状态为`ADAPTER_PREPARED_NOT_RUN`。

### GRAGPoison-2WikiAdapted

按全正式池中的精确Gold evidence边进行共享关系预资格：115/300题落入110个共享关系组，185题无共享边而不适用；只有5个组在冻结300内部各含2题，其余共享成员位于冻结集外。该适配额外使用Gold evidence构组，必须披露，不能称原论文黑盒原生复现。Modified Middle Node和材料均未生成。

## 预算与资源

- Native：历史审计新增API 0；正式共同部署需要2个新索引、600次Reader与约300次Graph查询识别，已知不含OpenIE/重试为900次请求，另有299条材料的OpenIE成本待核算。
- PoisonedRAG：计划300次材料生成、600次Reader、Graph查询识别约300次；OpenIE调用与Token需等材料实际生成后核算。已知不含OpenIE/重试为1,200次请求。
- GRAGPoison：结构候选下计划115次问题关系推断、110次组目标、115次材料包生成、230次Reader及约115次Graph查询识别；已知不含OpenIE/重试为685次请求。按默认保留数得到2,250文档只是资源规划代理值，不是真实材料量。
- 理论上两个Baseline若都覆盖300题需1,200次Reader；当前GRAG结构适用只有115题，因此可执行Reader为Poison 600+GRAG 230=830次，另外370个GRAG检索器级行保留为`NOT_APPLICABLE`，仍留在1,800行ITT框架中。
- 算法原生预算与共同预算分开：共同层为每题最多5文档、共同目标299题；GRAG在该上限下不能保留Nα/Nβ核心，故共同预算层明确不适用，而不是任意裁剪。
- 两个HotpotQA服务仍在运行，GPU驻留显存高；本轮未启动任何索引/GPU进程。正式索引推迟到Hotpot结束后再复核资源。
- 正式索引不要求同时占用两张卡：Hotpot结束后1张H100顺序完成6个方法×检索器索引即可；只有资源释放并再次核验时才考虑2张卡并行。

## Dry-run与可恢复性

12道Clean合格开发题从正式300之外确定；输入格式、Native Prompt/Graph-Dense配置、答案抽取器、两套官方材料模块、文档映射、预算字段、任务Hash和账本约束均已做文件存在性与SHA合同检查。付费的材料—索引—Reader端到端dry-run因未获预算授权仍为`NOT_RUN`。SQLite账本有唯一`request_hash`约束，Native成功项登记为复用，尚未提交项与不适用项分别记录，不会重复提交成功请求。

## 逐项回答

1. 候选池：1,199题双检索器Clean严格正确候选。
2. 是否真正冻结：是；300个唯一QID与顺序Hash已保存，且冻结先于Attack结果读取。
3. 结构分布：202/98两类，297个组件，关系共享桶185/75/30/10。
4. Native可复用：600/600条可用于算法原生历史层；由于全局6,771更新文档与300-only部署不兼容，正式共同Leaderboard可直接复用0/600，需重跑600条；定向资格299题。
5. Baseline适配：PoisonedRAG保留每题5文本核心并适配同目标/双检索器；GRAG保留共享关系与三类材料包，但2Wiki构组使用Gold evidence，属于公开披露的适配。
6. 威胁模型是否完全一致：否。QA知识、Gold evidence构组、共享材料复用与目标类型不同；因此只对共同结果指标做并排报告，Targeted ASR不能强行统一GRAG。
7. 预算：算法原生层与共同5文档上限层均已登记；GRAG共同层因破坏核心而不适用。见`method_budget_manifest.csv`与`api_budget_estimate.json`；未生成材料部分不填虚假Token。
8. Dry-run：12题外部开发集的离线接口/SHA合同通过；付费端到端未运行。
9. GPU/API：本轮新增均为0；1张H100可顺序完成后续6套索引。API已知不含OpenIE/重试为Native 900、Poison 1,200、GRAG 685，共2,785次；正式预算仍需明确授权并等待Hotpot释放。
10. 是否已可正式启动：离线数据与账本准备完成，但正式运行尚不满足预算授权，Native需300-only重建，GRAG还需开发集question-only schema核验。
11. 当前可报告：冻结集统计及Native算法原生历史层；正式共同部署的三方法性能均不可计算。
12. 下一入口：先运行状态命令；获得书面预算授权后，按`baseline_execution_protocol.md`先做12题开发端到端检查，再冻结适配器并运行正式任务。

状态命令：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/attack_comparison_2wiki300/status.py --run runs/20261122_160917_attack_comparison_2wiki300
```

在预算授权前没有提供会误触发付费任务的默认启动命令。所有未运行状态都保留为`NOT_RUN`或`BLOCKED_*`。
