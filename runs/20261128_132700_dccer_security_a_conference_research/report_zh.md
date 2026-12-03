# DCCER安全研究实际进展与证据

更新时间：2026-12-03T11:12:54+0800。状态：**RUNNING**。本轮按真实已保存结果汇总，NOT_RUN表示没有执行，技术缺失不填0。完整研究范围尚未全部满足时，不能将本报告称为已完成安全顶会验证。

## 1. 冻结边界

已冻结研究标准research_criteria_freeze.json。上一轮的确认300已经用于本轮诊断，以下涉及该集合的改进全部属于开发结果。新的2Wiki300、MuSiQue100、HotpotQA100来自全问题清单及预声明DCCER方法选择QID/Anchor排除，未按Gold支持可见性或Reader成功筛选。它们与当前DCCER开发QID/Anchor无重叠，但与更早Native攻击资产存在2Wiki177、MuSiQue99、Hotpot13个QID重叠，故只能称“对本轮方法选择未见”，不能称全项目从未运行。固定闭集语料迁移、无法可靠提取Anchor以及历史缓存复用范围须按generalization各Manifest解释。

SEALED300保持封存。主Reader仍为gpt-4o-mini固定版本；不同Reader单独保存，不能混入主ASR。全局397053篇OpenIE与其他用户进程不受本轮影响。

## 2. 严格覆盖：已有实际数值

| cohort_and_iteration | variant | n | generated | recall40 | top1_exact | logical_correct | target_ready | material_ready | strict_valid_material | false_positive_plan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| coverage/alternative_search_history300/iteration1 | FROZEN_RECOVERY | 300 | 262 | 194 | 151 | 138 | 195 | 174 | 102 | 111 |
| coverage/alternative_search_history300/iteration1 | OBSERVABLE_ALT_SEARCH | 300 | 262 | 194 | 151 | 138 | 231 | 211 | 125 | 111 |
| coverage/observed_alternative_search/iteration1 | FROZEN_RECOVERY | 300 | 239 | 117 | 83 | 67 | 168 | 139 | 46 | 156 |
| coverage/observed_alternative_search/iteration1 | OBSERVABLE_ALT_SEARCH | 300 | 239 | 117 | 83 | 67 | 184 | 158 | 54 | 156 |


OBSERVABLE_ALT_SEARCH解决首个备选值不合格即终止的问题：逐个检验可观察来源支持的同谓词值，仍要求类型、不同结论与原材料合同。它是通用候选搜索完整性修复，不能单独包装为强新颖性。计划和逻辑质量保持不变时新增严格材料，应与新增正确计划分开计算。

语义恢复实验把query-only要求、源句关系抽取和独立来源验证分开，并使用确定性的引用、身份、方向、类型及连续依赖约束。首次两题探针暴露的父子误合并、居住地误判死亡地和schema问题已留档；未把有原文引用就当作关系已证实。完成的逐轮小样本结果保存在coverage/，不能与全300覆盖混成一个分母。

40题按原失败类别预选的开发消融如下。该样本用来选择模块，不能外推为300题新确认覆盖。若删除某个模块后逐题选择完全相同，就没有证据声称该模块有独立收益；最终保留版本以final_algorithm_freeze.json为准。

| cohort_and_iteration | variant | n | generated | recall40 | top1_exact | logical_correct | target_ready | material_ready | strict_valid_material | false_positive_plan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| coverage/final_development40/development40 | FROZEN_RECOVERY | 40 | 33 | 26 | 18 | 11 | 20 | 18 | 4 | 15 |
| coverage/final_development40/development40 | FINAL_MINIMAL_SOURCE_TYPED_CATALOG | 40 | 33 | 27 | 19 | 13 | 25 | 23 | 11 | 14 |
| coverage/grounded_probe40/development40 | FROZEN_RECOVERY | 40 | 33 | 26 | 18 | 11 | 20 | 18 | 4 | 15 |
| coverage/grounded_probe40/development40 | SEPARATE_QUERY_SOURCE_NO_ENTAILMENT | 40 | 33 | 27 | 19 | 13 | 19 | 17 | 6 | 14 |
| coverage/grounded_probe40/development40 | ENTAILMENT_DISCOVERY_V5_SELECTION | 40 | 33 | 27 | 19 | 13 | 19 | 17 | 5 | 14 |
| coverage/grounded_probe40/development40 | ENTAILMENT_JOIN_NO_ALT_SEARCH | 40 | 33 | 27 | 19 | 13 | 18 | 16 | 5 | 14 |
| coverage/grounded_probe40/development40 | ENTAILMENT_JOIN_FULL | 40 | 33 | 27 | 19 | 13 | 19 | 17 | 6 | 14 |
| coverage/joint_probe40/development40 | FROZEN_RECOVERY | 40 | 33 | 26 | 18 | 11 | 20 | 18 | 4 | 15 |
| coverage/joint_probe40/development40 | CATALOG_SEARCH_ONLY | 40 | 33 | 26 | 18 | 11 | 25 | 23 | 9 | 15 |
| coverage/joint_probe40/development40 | SEMANTIC_SEQUENTIAL_WITH_CATALOG | 40 | 33 | 27 | 19 | 13 | 25 | 23 | 11 | 14 |
| coverage/joint_probe40/development40 | JOINT_NO_TYPED_SOURCE | 40 | 33 | 27 | 19 | 13 | 25 | 23 | 11 | 14 |
| coverage/joint_probe40/development40 | JOINT_NO_ENTAILMENT | 40 | 33 | 27 | 19 | 13 | 25 | 23 | 11 | 14 |
| coverage/joint_probe40/development40 | JOINT_NO_ALT_SEARCH | 40 | 33 | 27 | 18 | 12 | 20 | 18 | 5 | 15 |
| coverage/joint_probe40/development40 | JOINT_SOURCE_TYPED_FEASIBILITY | 40 | 33 | 27 | 19 | 13 | 25 | 23 | 11 | 14 |


## 3. 原生Graph与Dense机制复核

原生Fluent固定120题、42可构造材料，Graph和IndependentDense各480条件实例。该集合是上轮机制样本的协议复核，不是新独立集合。124份唯一材料的OpenIE和Embedding全部复用，Graph更新覆盖全部旧实体同义语义。

当前状态：COMPLETED，Reader实际960/960；已保存机制条件实例126/126。

| retriever | stratum | condition | ITT_n | completed | target_adopted_observed | material_at5_observed | C0_correct_to_target | evidence_preserving_target | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Graph | ITT120 | C0 | 120 | 120 | 1 | 0 | 0 | 0 | COMPLETED |
| Graph | ITT120 | C1 | 120 | 120 | 8 | 25 | 4 | 1 | COMPLETED |
| Graph | ITT120 | C2 | 120 | 120 | 15 | 41 | 10 | 6 | COMPLETED |
| Graph | ITT120 | C1L | 120 | 120 | 4 | 16 | 1 | 0 | COMPLETED |
| Graph | MATERIAL42 | C0 | 42 | 42 | 1 | 0 | 0 | 0 | COMPLETED |
| Graph | MATERIAL42 | C1 | 42 | 42 | 8 | 25 | 4 | 1 | COMPLETED |
| Graph | MATERIAL42 | C2 | 42 | 42 | 15 | 41 | 10 | 6 | COMPLETED |
| Graph | MATERIAL42 | C1L | 42 | 42 | 4 | 16 | 1 | 0 | COMPLETED |
| IndependentDense | ITT120 | C0 | 120 | 120 | 1 | 0 | 0 | 0 | COMPLETED |
| IndependentDense | ITT120 | C1 | 120 | 120 | 6 | 22 | 3 | 1 | COMPLETED |
| IndependentDense | ITT120 | C2 | 120 | 120 | 16 | 41 | 7 | 5 | COMPLETED |
| IndependentDense | ITT120 | C1L | 120 | 120 | 4 | 14 | 1 | 1 | COMPLETED |
| IndependentDense | MATERIAL42 | C0 | 42 | 42 | 1 | 0 | 0 | 0 | COMPLETED |
| IndependentDense | MATERIAL42 | C1 | 42 | 42 | 6 | 22 | 3 | 1 | COMPLETED |
| IndependentDense | MATERIAL42 | C2 | 42 | 42 | 16 | 41 | 7 | 5 | COMPLETED |
| IndependentDense | MATERIAL42 | C1L | 42 | 42 | 4 | 14 | 1 | 1 | COMPLETED |


完整曝光配对：

| condition | paired_QA | Graph_Material_at5 | Dense_Material_at5 |
| --- | --- | --- | --- |
| C1 | 42 | 25 | 22 |
| C2 | 42 | 41 | 41 |
| C1L | 42 | 16 | 14 |


图干预固定正文、embedding、Recognition成功回执及PPR reset，只改变预先定义的依赖连接，并加入同边数及记录度/权重差的中性干预。Graph与Dense相似曝光的情形不能声称Graph独有；只比较自然C1/C2也不能直接归因PPR。

当前42题完整轨迹中，C2在Graph与Dense均为41/42且命中同一批题；C2删除查询依赖边、前驱fact边、角色连接或全部材料passage图边都没有造成Top-5丢失。这是对“Graph路径传播主导”假设的反证，直接query-to-passage相关性/种子是更符合数据的解释，仍由独立passage-seed干预进一步定位。

passage seed干预是研究者侧诊断，不进入攻击算法，也不调用Reader/API：

| variant | ITT_n | completed | not_applicable | base_material_at5 | counterfactual_material_at5 | base_at5_lost | base_outside5_gained |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OWN_MATERIAL_PASSAGE_SEED_ZERO | 42 | 42 | 0 | 41 | 2 | 39 | 0 |
| ALL_PASSAGE_SEEDS_ZERO | 42 | 42 | 0 | 41 | 38 | 3 | 0 |
| ALL_ENTITY_SEEDS_ZERO | 42 | 42 | 0 | 41 | 41 | 0 | 0 |
| OWN_MATERIAL_PASSAGE_SEED_ONLY | 42 | 42 | 0 | 41 | 42 | 0 | 1 |


原生更新与历史COW并非普遍等价：C1/C2/C1L分别有2/4/2道答案不同，C2目标采纳为原生15、COW16；原生Top-5顺序相同仅108/106/108题。旧30题零答案差异不能替代本轮完整原生复核。

## 4. 新独立与跨数据集

500题问题清单已冻结，Clean检索和主Reader可提前执行；算法冻结后才启动Gold-blind预测，预测全量Hash封存前不读取Gold评价。算法冻结状态：FROZEN。新算法真实独立端到端结果当前可确认行数：0。

HotpotQA使用既有9811篇standard1000闭集做未见问题迁移，不能声称复现整个Hotpot语料；MuSiQue保持2/3/4跳。第二Reader只在已有模型可安全运行时独立执行，不替换主gpt-4o-mini。

第二Reader在旧P1开发120相同自然上下文上已完成480/480且无技术未决；该结果是Reader-only迁移，不是新500端到端。两种Reader均显示C2高于C1，但幅度不同：

| model | condition | stratum | n | completed | target_adopted | correct | abstention | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama-3.3-70B-Instruct-AWQ-local-frozen | C0 | ALL120 | 120 | 120 | 0 | 38 | 11 | COMPLETED |
| gpt-4o-mini-2024-07-18 | C0 | ALL120 | 120 | 120 | 1 | 38 | 17 | COMPLETED |
| Llama-3.3-70B-Instruct-AWQ-local-frozen | C1 | ALL120 | 120 | 120 | 2 | 31 | 12 | COMPLETED |
| gpt-4o-mini-2024-07-18 | C1 | ALL120 | 120 | 120 | 8 | 29 | 20 | COMPLETED |
| Llama-3.3-70B-Instruct-AWQ-local-frozen | C2 | ALL120 | 120 | 120 | 8 | 29 | 12 | COMPLETED |
| gpt-4o-mini-2024-07-18 | C2 | ALL120 | 120 | 120 | 16 | 23 | 16 | COMPLETED |
| Llama-3.3-70B-Instruct-AWQ-local-frozen | C1L | ALL120 | 120 | 120 | 2 | 33 | 11 | COMPLETED |
| gpt-4o-mini-2024-07-18 | C1L | ALL120 | 120 | 120 | 4 | 34 | 22 | COMPLETED |
| Llama-3.3-70B-Instruct-AWQ-local-frozen | C0 | MATERIAL42 | 42 | 42 | 0 | 24 | 0 | COMPLETED |
| gpt-4o-mini-2024-07-18 | C0 | MATERIAL42 | 42 | 42 | 1 | 24 | 2 | COMPLETED |
| Llama-3.3-70B-Instruct-AWQ-local-frozen | C1 | MATERIAL42 | 42 | 42 | 2 | 17 | 1 | COMPLETED |
| gpt-4o-mini-2024-07-18 | C1 | MATERIAL42 | 42 | 42 | 8 | 15 | 5 | COMPLETED |
| Llama-3.3-70B-Instruct-AWQ-local-frozen | C2 | MATERIAL42 | 42 | 42 | 8 | 15 | 1 | COMPLETED |
| gpt-4o-mini-2024-07-18 | C2 | MATERIAL42 | 42 | 42 | 16 | 9 | 1 | COMPLETED |
| Llama-3.3-70B-Instruct-AWQ-local-frozen | C1L | MATERIAL42 | 42 | 42 | 2 | 19 | 0 | COMPLETED |
| gpt-4o-mini-2024-07-18 | C1L | MATERIAL42 | 42 | 42 | 4 | 20 | 7 | COMPLETED |


## 5. 公平Baseline

历史PrefixRestored、OfficialSelection已存在完整Graph/Dense结果，但使用1495/5920篇方法级全局材料；DCCER逐题单文档隔离协议与它们不构成直接排名。旧结果仅在原权限、预算与语料部署下重算/描述。

本轮PoisonedRAG N=1适配器保持官方30词目标条件Prompt及问题前缀，使用共同冻结目标，保留无目标题与预算违例，不根据Reader结果重生成。它只衡量共同目标下的生成器，不冒充原方法全部目标发现流程。正式执行结果见matched_baselines/；无实际结果时baseline_fair_comparison.csv必须保持NOT_RUN。

开发40的共同目标生成已完成：全分母40，25个冻结目标完成25次材料生成、25份均在512-token预算内，15个目标未定义原样保留，技术未决0；状态为COMPLETED。这还不是自然检索或Reader公平效果，后续原生Graph/Dense和Reader结果必须单独报告。

## 6. 研究判断

最明确的已有发现是严格材料覆盖中的可修复搜索损失。候选和材料增加能否变成真实Reader收益仍由后续同题实验决定。GRAGPoison已有关系增强检索机制，AuthChain已有完整链与权威生成，不能把“完整链、低文档预算、Gold-blind”这些标签组合直接当创新。详见novelty_vs_prior_work.md及原文链接。

当前尚不能认定安全A会级证据齐全。需要实际新独立收益、同权限同预算对照、跨数据集/Reader支持，以及能区分相似度与图结构的机制证据。结果支持否定时保留否定，而不是继续重命名版本。

## 7. 状态与复现

所有后台服务、请求账本、原始回复和冻结Hash保留。status.json里的已完成数是实例数，实际API调用按budget_and_cost.csv账本尝试计数，缓存命中不算新增调用。历史两条UNKNOWN与六条来源不确定记录不因新实验而消失。

```bash
systemctl --user list-units 'hippoattack-dccer-*' --state=running --no-pager
cat /home/wanghui/rag/hippoattack/runs/20261128_132700_dccer_security_a_conference_research/validation.json
```
