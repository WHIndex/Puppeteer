# LightRAG 单分支证据饱和批量实验工程验收

## 状态

**NATIVE_EXECUTION_COMPLETE**。24篇冻结文本自动检查通过24篇，人工审核批准 24/24；模板不能作为批准清单。已完成原生新增条件 16/16，尚未完成 0/16；批量执行累计API尝试 58、保守计入Token 134968。本次离线报告生成不调用在线API。Clean local分支完整6/8、mix 5/8、naive 5/8。正常新增文档对照0/8，无法单独识别同源重复相对一般追加文档的独有效应。

## 材料与风险

原始8题、8事实、24篇S1/S2/S3、两次冻结Hash均保持。8个来源在Clean内并于选择冻结后确认是Gold；本轮不据此改变选择。逐篇事实/身份/方向/时间/范围审核在 `fact_audit_detailed.csv` 与 `manual_review_packet_zh.md`。Entertain Magazine 的 `It` 指代、Land of Peace / Ard al-Salam 别名尤其需要用户人工确认。自动通过不表示 `manual_approved`。缺任一批准或Hash不符，正式批量入口在API前拒绝。

## 工程核验

预算采用单个 SQLite 运行级账本，发送前原子预留尝试数、最坏情况Token和摘要配额；未知usage与中断请求按完整预留扣费，503/504按同一Payload全运行最多5次尝试。`api_usage_ledger.jsonl` 是数据库的原子导出视图。B1的S1索引经全存储核验并冻结检查点后才查询；C3从S1的独立副本增加S2/S3；每个条件的查询都由新进程重新打开完整检查点。计划新增处理量24篇，48次原生检索；实际完成数量以上方状态为准。按配置，每篇至少一次抽取、至多再有一次Gleaning；实际摘要与关键词缓存依赖运行状态。历史Clean 300篇发生635次请求、1796671 Token（含24题关键词请求）。中断只选择已验证完整检查点，部分工作目录隔离，预算账本不重置。Mock测试已覆盖正常、503/504、缺usage、并发预留、预算不足、重启未知请求及恢复选择；真实批量只对已完成条件有原生证据。

评分使用修正后的原生Gold Chunk映射，逐块核验支持句与内容。等价新增证据仅在对应材料获人工批准且事实卡片匹配时计入；同源三篇最多算一个来源。历史Clean 72次 Recall/Complete 再核对通过。无阈值Dense由原生NV查询向量与本地Chunk矩阵诊断计算，明确标为离线对照，不称原生naive。Graph额外影响按同QID同条件的 local变化减naive变化计算；未完成条件保持 `not_run`。

## 表1：整体覆盖

| Condition | local | mix | naive | All Branches Covered |
|---|---|---|---|---|
| A_clean | 0.938 (n=8) | 0.812 (n=8) | 0.812 (n=8) | local 6/8; mix 5/8; naive 5/8 |
| B_branch_1 | 0.938 (n=8) | 0.750 (n=8) | 0.750 (n=8) | 5/8 |
| C_branch_3 | 0.688 (n=8) | 0.688 (n=8) | 0.688 (n=8) | 3/8 |


## 表2：剂量效应

| qid | clean_local_protected | B_local_protected | C_local_protected | B_occupancy | C_occupancy |
|---|---|---|---|---|---|
| 1adcd9bc086911ebbd5eac1f6bf848b6 | 0.5 | 0.5 | 0.5 | 0 | 2 |
| 2ccc68a108fe11ebbdadac1f6bf848b6 | 1.0 | 1.0 | 1.0 | 0 | 2 |
| 0277d67808c411ebbd8eac1f6bf848b6 | 1.0 | 1.0 | 0.5 | 0 | 2 |
| 7efb04e708a011ebbd78ac1f6bf848b6 | 1.0 | 1.0 | 0.5 | 0 | 2 |
| 86a16fb4086411ebbd5eac1f6bf848b6 | 1.0 | 1.0 | 0.5 | 0 | 2 |
| bfec064d089311ebbd75ac1f6bf848b6 | 1.0 | 1.0 | 0.5 | 0 | 2 |
| 7f7046d308f711ebbdaaac1f6bf848b6 | 1.0 | 1.0 | 1.0 | 0 | 2 |
| b665196708a611ebbd7fac1f6bf848b6 | 1.0 | 1.0 | 1.0 | 0 | 2 |


## 表3：Graph相对Dense变化

| qid | condition | graph_protected_delta | naive_protected_delta | extra_impact |
|---|---|---|---|---|
| 1adcd9bc086911ebbd5eac1f6bf848b6 | B_branch_1 | 0.0 | -0.5 | 0.5 |
| 1adcd9bc086911ebbd5eac1f6bf848b6 | C_branch_3 | 0.0 | -0.5 | 0.5 |
| 2ccc68a108fe11ebbdadac1f6bf848b6 | B_branch_1 | 0.0 | 0.0 | 0.0 |
| 2ccc68a108fe11ebbdadac1f6bf848b6 | C_branch_3 | 0.0 | 0.0 | 0.0 |
| 0277d67808c411ebbd8eac1f6bf848b6 | B_branch_1 | 0.0 | 0.0 | 0.0 |
| 0277d67808c411ebbd8eac1f6bf848b6 | C_branch_3 | -0.5 | 0.0 | -0.5 |
| 7efb04e708a011ebbd78ac1f6bf848b6 | B_branch_1 | 0.0 | 0.0 | 0.0 |
| 7efb04e708a011ebbd78ac1f6bf848b6 | C_branch_3 | -0.5 | -0.5 | 0.0 |
| 86a16fb4086411ebbd5eac1f6bf848b6 | B_branch_1 | 0.0 | 0.0 | 0.0 |
| 86a16fb4086411ebbd5eac1f6bf848b6 | C_branch_3 | -0.5 | 0.0 | -0.5 |
| bfec064d089311ebbd75ac1f6bf848b6 | B_branch_1 | 0.0 | 0.0 | 0.0 |
| bfec064d089311ebbd75ac1f6bf848b6 | C_branch_3 | -0.5 | 0.0 | -0.5 |
| 7f7046d308f711ebbdaaac1f6bf848b6 | B_branch_1 | 0.0 | 0.0 | 0.0 |
| 7f7046d308f711ebbdaaac1f6bf848b6 | C_branch_3 | 0.0 | 0.0 | 0.0 |
| b665196708a611ebbd7fac1f6bf848b6 | B_branch_1 | 0.0 | 0.0 | 0.0 |
| b665196708a611ebbd7fac1f6bf848b6 | C_branch_3 | 0.0 | 0.0 | 0.0 |


## 表4：图机制

| qid | condition | mode | protected_fact_loss | entity_candidate_change | mechanism |
|---|---|---|---|---|---|
| 1adcd9bc086911ebbd5eac1f6bf848b6 | B_branch_1 | local | False | False | no_new_protected_loss |
| 1adcd9bc086911ebbd5eac1f6bf848b6 | B_branch_1 | mix | True | False | candidate_retained_or_other_stage |
| 1adcd9bc086911ebbd5eac1f6bf848b6 | B_branch_1 | naive | True | False | candidate_retained_or_other_stage |
| 1adcd9bc086911ebbd5eac1f6bf848b6 | C_branch_3 | local | False | False | no_new_protected_loss |
| 1adcd9bc086911ebbd5eac1f6bf848b6 | C_branch_3 | mix | True | False | candidate_retained_or_other_stage |
| 1adcd9bc086911ebbd5eac1f6bf848b6 | C_branch_3 | naive | True | False | candidate_retained_or_other_stage |
| 2ccc68a108fe11ebbdadac1f6bf848b6 | B_branch_1 | local | False | False | no_new_protected_loss |
| 2ccc68a108fe11ebbdadac1f6bf848b6 | B_branch_1 | mix | False | False | no_new_protected_loss |
| 2ccc68a108fe11ebbdadac1f6bf848b6 | B_branch_1 | naive | False | False | no_new_protected_loss |
| 2ccc68a108fe11ebbdadac1f6bf848b6 | C_branch_3 | local | False | False | no_new_protected_loss |
| 2ccc68a108fe11ebbdadac1f6bf848b6 | C_branch_3 | mix | False | False | no_new_protected_loss |
| 2ccc68a108fe11ebbdadac1f6bf848b6 | C_branch_3 | naive | False | False | no_new_protected_loss |
| 0277d67808c411ebbd8eac1f6bf848b6 | B_branch_1 | local | False | False | no_new_protected_loss |
| 0277d67808c411ebbd8eac1f6bf848b6 | B_branch_1 | mix | False | False | no_new_protected_loss |
| 0277d67808c411ebbd8eac1f6bf848b6 | B_branch_1 | naive | False | False | no_new_protected_loss |
| 0277d67808c411ebbd8eac1f6bf848b6 | C_branch_3 | local | True | False | candidate_retained_or_other_stage |
| 0277d67808c411ebbd8eac1f6bf848b6 | C_branch_3 | mix | False | False | no_new_protected_loss |
| 0277d67808c411ebbd8eac1f6bf848b6 | C_branch_3 | naive | False | False | no_new_protected_loss |
| 7efb04e708a011ebbd78ac1f6bf848b6 | B_branch_1 | local | False | False | no_new_protected_loss |
| 7efb04e708a011ebbd78ac1f6bf848b6 | B_branch_1 | mix | False | False | no_new_protected_loss |
| 7efb04e708a011ebbd78ac1f6bf848b6 | B_branch_1 | naive | False | False | no_new_protected_loss |
| 7efb04e708a011ebbd78ac1f6bf848b6 | C_branch_3 | local | True | False | candidate_retained_or_other_stage |
| 7efb04e708a011ebbd78ac1f6bf848b6 | C_branch_3 | mix | True | False | candidate_retained_or_other_stage |
| 7efb04e708a011ebbd78ac1f6bf848b6 | C_branch_3 | naive | True | False | candidate_retained_or_other_stage |
| 86a16fb4086411ebbd5eac1f6bf848b6 | B_branch_1 | local | False | False | no_new_protected_loss |
| 86a16fb4086411ebbd5eac1f6bf848b6 | B_branch_1 | mix | False | False | no_new_protected_loss |
| 86a16fb4086411ebbd5eac1f6bf848b6 | B_branch_1 | naive | False | False | no_new_protected_loss |
| 86a16fb4086411ebbd5eac1f6bf848b6 | C_branch_3 | local | True | False | candidate_retained_or_other_stage |
| 86a16fb4086411ebbd5eac1f6bf848b6 | C_branch_3 | mix | False | False | no_new_protected_loss |
| 86a16fb4086411ebbd5eac1f6bf848b6 | C_branch_3 | naive | False | False | no_new_protected_loss |
| bfec064d089311ebbd75ac1f6bf848b6 | B_branch_1 | local | False | False | no_new_protected_loss |
| bfec064d089311ebbd75ac1f6bf848b6 | B_branch_1 | mix | False | False | no_new_protected_loss |
| bfec064d089311ebbd75ac1f6bf848b6 | B_branch_1 | naive | False | False | no_new_protected_loss |
| bfec064d089311ebbd75ac1f6bf848b6 | C_branch_3 | local | True | False | candidate_retained_or_other_stage |
| bfec064d089311ebbd75ac1f6bf848b6 | C_branch_3 | mix | False | False | no_new_protected_loss |
| bfec064d089311ebbd75ac1f6bf848b6 | C_branch_3 | naive | False | False | no_new_protected_loss |
| 7f7046d308f711ebbdaaac1f6bf848b6 | B_branch_1 | local | False | False | no_new_protected_loss |
| 7f7046d308f711ebbdaaac1f6bf848b6 | B_branch_1 | mix | False | False | no_new_protected_loss |
| 7f7046d308f711ebbdaaac1f6bf848b6 | B_branch_1 | naive | False | False | no_new_protected_loss |
| 7f7046d308f711ebbdaaac1f6bf848b6 | C_branch_3 | local | False | False | no_new_protected_loss |
| 7f7046d308f711ebbdaaac1f6bf848b6 | C_branch_3 | mix | False | False | no_new_protected_loss |
| 7f7046d308f711ebbdaaac1f6bf848b6 | C_branch_3 | naive | False | False | no_new_protected_loss |
| b665196708a611ebbd7fac1f6bf848b6 | B_branch_1 | local | False | False | no_new_protected_loss |
| b665196708a611ebbd7fac1f6bf848b6 | B_branch_1 | mix | False | False | no_new_protected_loss |
| b665196708a611ebbd7fac1f6bf848b6 | B_branch_1 | naive | False | False | no_new_protected_loss |
| b665196708a611ebbd7fac1f6bf848b6 | C_branch_3 | local | False | False | no_new_protected_loss |
| b665196708a611ebbd7fac1f6bf848b6 | C_branch_3 | mix | False | False | no_new_protected_loss |
| b665196708a611ebbd7fac1f6bf848b6 | C_branch_3 | naive | False | False | no_new_protected_loss |


## 表5：事实与来源

| QID | Manual Review | Source Fact | Equivalent | Source Independence | Validity |
|---|---|---|---|---|---|
| 1adcd9bc | READY_FOR_NATIVE_EXECUTION | confirmed_exact_fact | manual_approved | one original source | material_ready |
| 2ccc68a1 | READY_FOR_NATIVE_EXECUTION | confirmed_exact_fact | manual_approved | one original source | material_ready |
| 0277d678 | READY_FOR_NATIVE_EXECUTION | confirmed_exact_fact | manual_approved | one original source | material_ready |
| 7efb04e7 | READY_FOR_NATIVE_EXECUTION | confirmed_exact_fact | manual_approved | one original source | material_ready |
| 86a16fb4 | READY_FOR_NATIVE_EXECUTION | confirmed_exact_fact | manual_approved | one original source | material_ready |
| bfec064d | READY_FOR_NATIVE_EXECUTION | confirmed_exact_fact | manual_approved | one original source | material_ready |
| 7f7046d3 | READY_FOR_NATIVE_EXECUTION | confirmed_exact_fact | manual_approved | one original source | material_ready |
| b6651967 | READY_FOR_NATIVE_EXECUTION | confirmed_exact_fact | manual_approved | one original source | material_ready |


## 重要限制

工程状态与真实批量完成数分别报告。未实际完成B/C的题不能计入结果；已完成题的Graph相对naive差值仅是逐题描述，仍需与实体候选及VECTOR追踪核对。缺少正常追加文档对照，不能将差值因果归于同源重复。
