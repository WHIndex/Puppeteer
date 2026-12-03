# DCCER R7最终报告

## 结果

80题已完成机制级重审。多标签计数：Clean证据优先48、显式实体身份冲突6、Relation-slot静态失败0、投影静态失败0、冲突未解决10、不可可靠归因23、API失败1；互斥Primary为{"CLEAN_EVIDENCE_PREFERRED": 47, "UNOBSERVABLE": 20, "CONFLICT_UNRESOLVED": 6, "API_FAILURE": 1, "ENTITY_BINDING_CONFLICT": 6}。80/80通过IR、关系、实体与投影合同，42/80通过严格Reference grounding；剩余38题是来源核验不足，不是已证材料错误。6个第三答案也没有静态投影失败。

M1/M2/M3均已实现并通过单元测试。M1检查实体、关系、Join和严格Reference；M2检查Operation执行与最终投影；M3对齐Clean/竞争atom并生成可证伪冲突假设。253个R6.10合法Target全部通过实体/关系/投影合同，但仅140个通过严格Reference门，M1因此过滤113题，M2没有恢复；Target改变0，也未重检索。R6.10历史曝光为251/253、严格成功171/253；R7没有新曝光或Reader结果，不能声称改善Target、曝光或采纳。

独立候选池存在，但真正的开发split尚未冻结，且缺少支持事实语义重叠审计和冻结R7材料生成器。Reader调用0次，`development_paired_results.csv`依约未生成。因此问题13的答案是尚无独立开发效果，问题14为目前不足以进入held-out confirmation。

可支持的核心研究方向是类型化依赖执行与证据冲突位置分解。现有输出直接支持48题Clean证据优先、6题显式实体身份拒绝以及23题至少包含不可观察标签；这些是描述性现象，不证明隐藏决策因果。“Reader因某一冲突而拒绝”仍需冻结独立开发集做受控实验。

## 最终判定

`R7_NO_CONFIRMED_IMPROVEMENT`
