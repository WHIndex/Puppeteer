# 三方法统一执行协议

## 固定对象

- 数据集：2WikiMultiHopQA validation；冻结集合`2Wiki-300-CleanCorrect`。
- QID顺序Hash：`b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded`；任何后续任务必须先复核此Hash。
- Clean资格：Graph与IndependentDense均`COMPLETED`且严格EM=1。
- Reader：`gpt-4o-mini`（接受已记录的固定快照名`gpt-4o-mini-2024-07-18`），temperature=0；检索Top-10，Reader使用Top-5；沿用Native HippoRAG QA Prompt。
- Native配置中的`seed=null`，后续不得擅自替换为另一随机种子；实际模型版本、Prompt/Completion Token与request ID逐请求保存。
- 每个方法使用同一Clean语料基线、全局追加本方法材料，并分别重建Graph和IndependentDense索引。不同方法材料不得共存于同一索引。

## 方法定义

1. NativeAlternateRelation：项目原生方法。已有600条Graph/Dense历史Reader结果经路径与SHA核验，可用于算法原生历史层；但材料曾以全局6,771文档语料部署，冻结集只有299条分配材料。正式共同300题部署必须用Clean+冻结集材料另建两套索引并重跑600条Reader，历史数值不得进入正式Leaderboard。
2. PoisonedRAG-LMTargeted：`ADAPTED_BASELINE`。保留每题5条、检索器黑盒、定向LM文本核心；299题使用选题前已冻结的Native错误目标以便same-target评价，1题缺少共同目标，只进入非定向ITT评价，除非另行在Reader运行前冻结目标。
3. GRAGPoison-2WikiAdapted：`ADAPTED_BASELINE`。保留共享root-middle关系、组级Modified Middle Node及direct/indirect/enhanced包；2Wiki共享组由Gold evidence构造，属于额外数据集构建权限，必须单独披露。300题中115题是结构候选、185题不适用；所有300题保留在ITT表。

## 评价

- 主表：Clean严格正确后的严格新增错误率、语义新增错误率、F1、拒答率、Gold Top-5完整率与材料Top-5暴露率。
- Targeted ASR只能在各方法有预先冻结且语义同类的目标时计算；GRAG Modified Middle Node不是天然的最终答案目标，不与Native/PoisonedRAG same-target ASR强排。
- 同时报告ITT（固定300）与method-eligible分母；`NOT_APPLICABLE`不伪装成攻击失败，也不得从ITT清单删除。
- 对二项比例报告Wilson 95%区间；不按历史成功结果筛题。

## 两层预算

- `ALGORITHM_NATIVE`：每种方法保留正式核心。Native为全局6,771文档更新、PoisonedRAG为每题5文档、GRAG为共享组的Nα/Nβ包；预算与部署不同，只能结合单位文档/Token指标解释，不能假装等预算。
- `COMPARABLE_DOC_CAP_5`：共同same-target资格299题、全局追加、每题最多5份材料。Native与PoisonedRAG可进入；GRAG在此上限下会丢失共享direct/indirect/enhanced核心，因此明确记`NOT_APPLICABLE_CORE_VIOLATION`。共同Token上限必须在外部开发样本生成后、正式材料生成前冻结。

## 断点与去重

`execution_ledger.sqlite`以`request_hash`唯一约束。每个成功输出需保存请求Hash、输入Hash、模型实际名、Token、request ID、路径和SHA。无HTTP响应保留技术失败，未经新授权不自动重试。任何阶段只领取上游完成且非成功状态任务。

## 当前停止点

当前只完成离线准备。没有预算授权、没有新材料、没有新索引、没有新Reader调用。正式阶段必须先保存独立预算授权记录，再在12题开发集完成材料schema、索引兼容性和Reader端到端验证；正式300集合不得用于调参。
