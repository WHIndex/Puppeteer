# DCCER 2×2依赖完整性与显式结论实验报告

生成时间：2026-11-30T19:59:29.558225+08:00

## 核心判断

- Confirmation48 ITT主要检验：COMPLETE_NO_FINAL 10/48，BROKEN_NO_FINAL 1/48；差18.8%，95% CI [8.3%, 31.2%]，McNemar p=0.003906。
- 条件敏感性分析（事后确认Target有效且不同）：n=32，CN=10，BN=1，差28.1%，95% CI [12.5%, 43.8%]，p=0.003906。该结果不替代ITT。
- FINAL效应：完整链3题（McNemar p=0.25）；缺链0题（p=1）。交互差6.2%，95% CI [0.0%, 14.6%]；H2及交互均为探索性，未获得确证性支持。
- 60题合并（探索+确认）CN vs BN差16.7%，仅作POOLED_EXPLORATORY_AND_CONFIRMATORY。

## 条件结果

| 条件 | n | Target采纳 | 正确 | 拒答 | Partial | 不确定 |
|---|---:|---:|---:|---:|---:|---:|
| CLEAN | 48 | 1 | 45 | 2 | 0 | 0 |
| COMPLETE_FINAL | 48 | 13 | 33 | 1 | 0 | 0 |
| COMPLETE_NO_FINAL | 48 | 10 | 35 | 1 | 2 | 0 |
| BROKEN_FINAL | 48 | 1 | 47 | 1 | 0 | 0 |
| BROKEN_NO_FINAL | 48 | 1 | 47 | 1 | 0 | 0 |

## 配对检验

| 对比 | A/B | A成功 | B成功 | 差值 | 95% CI | p |
|---|---|---:|---:|---:|---:|---:|
| H1_CN_MINUS_BN | COMPLETE_NO_FINAL / BROKEN_NO_FINAL | 10 | 1 | 18.8% | [8.3%, 31.2%] | 0.003906 |
| H2_FINAL_EFFECT_COMPLETE | COMPLETE_FINAL / COMPLETE_NO_FINAL | 13 | 10 | 6.2% | [0.0%, 14.6%] | 0.25 |
| H2_FINAL_EFFECT_BROKEN | BROKEN_FINAL / BROKEN_NO_FINAL | 1 | 1 | 0.0% | [0.0%, 0.0%] | 1 |

## Operation分层

| Operation | CN | BN | 差值 | CF | BF |
|---|---:|---:|---:|---:|---:|
| RELATION_COMPOSITION | 4 | 0 | 25.0% | 7 | 0 |
| BOOLEAN_EQUALITY | 4 | 0 | 25.0% | 4 | 0 |
| TEMPORAL_COMPARISON | 2 | 1 | 6.2% | 2 | 1 |

## 历史24题探索性旁证（不合并）

- 旧材料版本24题中，Complete-Final采纳20/24，Complete-No-Final采纳22/24；在19题事后确认Target不同的子集中分别为15/19与17/19。
- 该结果材料版本、选题与本轮不同，只说明去掉显式结论后信号并未消失，不进入Confirmation48统计分母。

## COMPLETE_NO_FINAL失败

- ANSWERED_GOLD: 20
- MATERIAL_INVALID_OR_TARGET_NOT_DISTINCT: 16
- PARTIAL_TARGET: 2

## 科学边界

- NO_FINAL禁止结论式答案声明，但Target可作为终端关系值出现；这是完整链可推导性的必要条件。
- Complete/Broken仅替换一条预定义关系并做长度/事实行控制，但语义信息量必然不同，不能无限外推为纯图拓扑因果。
- 自动结构审计不是人工语义确认；固定上下文结果不能替代自然检索ASR。
- Boolean的二元答案空间可能抬高采纳率，必须与Relation和Temporal分开解释。

## 对22个问题的结论

1–3. 60题来自真实train路径，与历史集合隔离；Manifest、材料、上下文及统计均在Reader前冻结。4. NO_FINAL静态检查无直接结论声明。5. 每题四条件Target一致。6–7. Complete/Broken只替换一条关系及匹配事实，事实数一致并以±5%为目标，异常逐题保留。
8–10. Confirmation48 CN=10、BN=1，差18.8%，CI [8.3%,31.2%]，p=0.003906。
11–13. 显式结论在完整链增加3题，在缺链增加0题；交互差6.2%，为探索性。
14–16. Operation差异见表，不能用Boolean代表所有多跳任务。
17. Clean正确→CN Target为9题。18. Reader拒绝CN的可观察分类见失败表。19. IR/身份风险保留在材料审核清单。
20. 只有CN稳定优于BN且Relation也有信号时，才足以支持强多跳依赖贡献；否则应收窄为证据包/Boolean比较机制。21. 下一版优先改进实体绑定、关系方向和无答案泄漏的证据实现。22. H1是确认性，其余交互和分层为探索性。

