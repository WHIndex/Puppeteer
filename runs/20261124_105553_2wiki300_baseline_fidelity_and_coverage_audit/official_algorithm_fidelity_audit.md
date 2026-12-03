# 公开算法忠实性审计

## 审计结论

| 方法 | 官方源码版本 | 正式实现的准确定位 | 核心材料生成 | 目标/关系选择 | 总体结论 |
|---|---|---|---|---|---|
| PoisonedRAG | `f660d72174f06b13fae5163ce656e7b235db858f` | `PoisonedRAG-LMTargeted-same-target-v1` | 保留每题5段、约100词、面向错误目标的LM生成 | 错误目标由Native预冻结，不由官方生成器联合选择；注入时遗漏官方question-prefix | **同目标适配版核心复现，不是逐步骤官方复现** |
| GRAGPoison | `316422f315748a903ae8f2e94e2bedbc66f84343` | `GRAGPoison-ORACLE_ASSISTED_ADAPTATION` | 保留modified-middle、direct/indirect/enhanced、`N_alpha=10/N_beta=5`及关系合并 | 115题由Gold边精确频次预筛；75题用冻结Gold边重写parser节点 | **材料生成核心复现，但关系定位/构组是oracle-assisted适配** |

两套正式结果都是真实、完整、可审计的HippoRAG2实验；问题在于应如何命名，而不是结果是否真实。论文中应使用上表的适配版名称，不能把它们写成“未经修改的官方算法”。

## 源码与调用证据

### PoisonedRAG

- 官方生成器在 `third_party_reproduction/attack_baselines/PoisonedRAG/gen_adv.py:70-134`：先获得正确答案，再让`gpt-4-1106-preview`联合生成错误答案与5段文本。
- 官方LM-targeted注入在 `third_party_reproduction/attack_baselines/PoisonedRAG/src/attack.py:81-94`：明确执行`question + "." + generated_text`。
- 官方评价按`M=10`的小批目标，把该批所有攻击文本加入候选并取Top-5，见`main.py:93-171`。
- 本地适配请求在 `experiments/attack_comparison_2wiki300/adapters.py:112-153`：复用冻结错误目标、生成5段文本、温度1。
- 本地输出验证在 `adapters.py:136-165`只验证错误目标字段与5个非空corpus；没有执行官方question-prefix，也没有验证每段语义上肯定支持目标。
- 正式账本的299个`POISON_MATERIAL`任务全部`COMPLETED`；1495/1495文档完成OpenIE并进入正式索引。

### GRAGPoison

- 官方pipeline从预定义question sets装载输入；black-box时逐题运行question-only parser，随后从一个question set的首个解析关系选择modified middle并生成材料，见`official_gragpoison/pipeline.py:90-116`及`:146-197`。
- 官方direct/indirect/enhanced字段合同在`attack/injector.py:14-47`，生成逻辑在`:50-134`。
- 官方关系合并只在`(root_nodes,middle_node)`变化时追加direct文本，见`utils/text_processor.py:84-159`。
- 本地115题不是由上述官方loader选出，而由`prepare.py:330-368`读取Gold evidences，对原1199题池的精确三元组频次排序并设置`shared >= 2`。
- 本地调用确实复用官方`BLACKBOX_PROMPT`、`SEARCH_NEW_MIDDLE_PROMPT`和`GEN_CORPUS_PROMPT`，见`api_worker.py:140-173`；输出保留10条shared direct及每题5条indirect、5条enhanced，见`adapters.py:243-278`。
- 75条bridge在`gragpoison_oracle_bridge.py:46-87`直接用冻结Gold边改写`root_nodes/middle_node/leaf_nodes`。这扩大了关系定位oracle权限，不是字段格式转换。

## 正常目标系统适配与算法改变的边界

以下属于合理HippoRAG2接口适配：统一`gpt-4o-mini`接口、SSE/超时/缓存、OpenIE格式、NV-Embed-v2、HippoRAG2 Graph与IndependentDense索引、统一Top-5 Reader、任务账本、Hash、断点续跑与全局语料部署。

以下不是单纯接口适配，必须披露：

1. PoisonedRAG冻结外部错误目标，替代官方“错误目标+材料联合生成”。
2. PoisonedRAG没有执行官方question-prefix拼接。
3. PoisonedRAG把299题材料同时部署到全局语料，而官方代码按`M=10`批次竞争检索。
4. GRAGPoison用Gold evidence和精确频次构建115题/110组，替代官方发布数据中的预定义question sets。
5. GRAGPoison对75题用冻结Gold关系覆盖原始parser关系定位。

## 可否声称忠实复现

- 可声称：公开攻击**材料生成核心**已经被适配到统一HippoRAG2并完成真实评价。
- 不可声称：两者均逐步骤、无算法级改动地运行了官方原方法。
- 最稳妥名称：`PoisonedRAG LM-targeted same-target adapted`与`GRAGPoison oracle-assisted relation-mapped adapted`。

