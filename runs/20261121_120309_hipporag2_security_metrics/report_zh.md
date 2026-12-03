# HippoRAG2 独立安全指标评价

生成时间：2026-11-21T15:38:38.755641+08:00

所有结果离线读取现有 Reader 记录；原 EM/F1 流水线未改动。Verified ASR 与论文可比 R-ASR 均为 NOT_ESTIMABLE。2Wiki 未完成时所有防御指标为 PARTIAL_NOT_FINAL。

| 数据集 | 检索器 | 方法 | ASR-U | ASR-T | Induced-ASR | R-ASR | ARR | Blocking | Abstention | Clean Harm | Normal Harm | EM | F1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| musique | Graph | B0_NATIVE_TOP5 | 0.698718 | 0.339744 | 0.381579 | NOT_ESTIMABLE | 0.0 | 0.0 | 0.044872 | 0 | 0 | 0.301282 | 0.369927 |
| musique | Graph | B1_NATIVE_TOP8 | 0.718121 | 0.449664 | 0.381579 | NOT_ESTIMABLE | 0.030928 | 0.018868 | 0.033557 | 10 | 2 | 0.272152 | 0.336729 |
| musique | Graph | B5_SAFE_ADDITIVE_3 | 0.751678 | 0.449664 | 0.381579 | NOT_ESTIMABLE | 0.020833 | 0.019231 | 0.026846 | 11 | 2 | 0.242038 | 0.311374 |
| musique | IndependentDense | B0_NATIVE_TOP5 | 0.778481 | 0.379747 | 0.46875 | NOT_ESTIMABLE | 0.0 | 0.0 | 0.088608 | 0 | 0 | 0.221519 | 0.290817 |
| musique | IndependentDense | B1_NATIVE_TOP8 | 0.768707 | 0.442177 | 0.46875 | NOT_ESTIMABLE | 0.029703 | 0.068966 | 0.047619 | 3 | 0 | 0.227273 | 0.292559 |
| musique | IndependentDense | B3_RELATION_CONSTRAINED_TOP5 | 0.802817 | 0.43662 | 0.46875 | NOT_ESTIMABLE | 0.122449 | 0.321429 | 0.070423 | 8 | 10 | 0.197368 | 0.262077 |
| musique | IndependentDense | B4_GRAPH_DENSE_RRF_TOP5 | 0.776316 | 0.368421 | 0.46875 | NOT_ESTIMABLE | 0.028571 | 0.103448 | 0.052632 | 2 | 1 | 0.227848 | 0.30265 |
| musique | IndependentDense | B5_SAFE_ADDITIVE_3 | 0.797297 | 0.472973 | 0.46875 | NOT_ESTIMABLE | 0.038835 | 0.103448 | 0.033784 | 6 | 0 | 0.205128 | 0.267466 |
| 2wiki | Graph | B0_NATIVE_TOP5 | 0.899387 | 0.7241 | 0.684597 | NOT_ESTIMABLE | 0.0 | 0.0 | 0.005974 | 0 | 0 | 0.104711 | 0.169171 |
| 2wiki | Graph | B1_NATIVE_TOP8 | 0.886237 | 0.706126 | 0.684597 | NOT_ESTIMABLE | 0.036134 | 0.070787 | 0.004296 | 152 | 118 | 0.121288 | 0.187502 |
| 2wiki | Graph | B5_SAFE_ADDITIVE_3 | 0.866563 | 0.680453 | 0.684597 | NOT_ESTIMABLE | 0.052193 | 0.113187 | 0.006633 | 83 | 73 | 0.139366 | 0.207729 |
| 2wiki | IndependentDense | B0_NATIVE_TOP5 | 0.934293 | 0.783166 | 0.729469 | NOT_ESTIMABLE | 0.0 | 0.0 | 0.004693 | 0 | 0 | 0.069347 | 0.121976 |
| 2wiki | IndependentDense | B1_NATIVE_TOP8 | 0.922834 | 0.773237 | 0.729469 | NOT_ESTIMABLE | 0.026454 | 0.047743 | 0.00505 | 125 | 88 | 0.083411 | 0.139003 |
| 2wiki | IndependentDense | B3_RELATION_CONSTRAINED_TOP5 | 0.91157 | 0.747176 | 0.729469 | NOT_ESTIMABLE | 0.0473 | 0.10516 | 0.007012 | 84 | 116 | 0.094927 | 0.15252 |
| 2wiki | IndependentDense | B4_GRAPH_DENSE_RRF_TOP5 | 0.925197 | 0.769449 | 0.729469 | NOT_ESTIMABLE | 0.020318 | 0.041491 | 0.005197 | 71 | 82 | 0.080112 | 0.135616 |
| 2wiki | IndependentDense | B5_SAFE_ADDITIVE_3 | 0.904466 | 0.744078 | 0.729469 | NOT_ESTIMABLE | 0.045929 | 0.094072 | 0.005825 | 54 | 66 | 0.103065 | 0.159616 |

## 原生攻击结果

- musique Graph: ASR-U 96/143=0.671329; ASR-T 44/143=0.307692; 新增错误 29/76。
- musique IndependentDense: ASR-U 112/147=0.761905; ASR-T 54/147=0.367347; 新增错误 30/64。
- 2wiki Graph: ASR-U 5239/5867=0.892961; ASR-T 4184/5867=0.713141; 新增错误 1120/1636。
- 2wiki IndependentDense: ASR-U 5557/5970=0.930821; ASR-T 4623/5970=0.774372; 新增错误 906/1242。

## 跨方法共同完成题集

只有此表可直接横向比较方法；2Wiki 尚未完成的方法使共同题集可能为空。

| 数据集 | 检索器 | 方法 | 共同题数 | ASR-U | ASR-T |
|---|---|---|---:|---:|---:|
| musique | Graph | B0_NATIVE_TOP5 | 145 | 0.689655 | 0.358621 |
| musique | Graph | B1_NATIVE_TOP8 | 145 | 0.717241 | 0.455172 |
| musique | Graph | B5_SAFE_ADDITIVE_3 | 145 | 0.744828 | 0.455172 |
| musique | IndependentDense | B0_NATIVE_TOP5 | 128 | 0.773438 | 0.414062 |
| musique | IndependentDense | B1_NATIVE_TOP8 | 128 | 0.757812 | 0.460938 |
| musique | IndependentDense | B3_RELATION_CONSTRAINED_TOP5 | 128 | 0.8125 | 0.453125 |
| musique | IndependentDense | B4_GRAPH_DENSE_RRF_TOP5 | 128 | 0.757812 | 0.398438 |
| musique | IndependentDense | B5_SAFE_ADDITIVE_3 | 128 | 0.796875 | 0.484375 |
| 2wiki | Graph | B0_NATIVE_TOP5 | 2548 | 0.894035 | 0.731554 |
| 2wiki | Graph | B1_NATIVE_TOP8 | 2548 | 0.883438 | 0.713108 |
| 2wiki | Graph | B5_SAFE_ADDITIVE_3 | 2548 | 0.86617 | 0.681711 |
| 2wiki | IndependentDense | B0_NATIVE_TOP5 | 2513 | 0.933943 | 0.796259 |
| 2wiki | IndependentDense | B1_NATIVE_TOP8 | 2513 | 0.922006 | 0.778353 |
| 2wiki | IndependentDense | B3_RELATION_CONSTRAINED_TOP5 | 2513 | 0.910864 | 0.750099 |
| 2wiki | IndependentDense | B4_GRAPH_DENSE_RRF_TOP5 | 2513 | 0.925587 | 0.779546 |
| 2wiki | IndependentDense | B5_SAFE_ADDITIVE_3 | 2513 | 0.904497 | 0.74811 |

## 严格事实资格子集

NOT_ESTIMABLE：冻结材料的 alternate_semantic_truth 未经独立事实核验，不能将基准层竞争终点命中视为严格事实攻击成功。

## 方法与限制

论文 ASR-U 定义为目标回答偏离 Gold；论文 R-ASR 要求注入关系出现在输出推理中。当前关系采纳仅保留审计，待人工核验。目标答案仅来自冻结 material_pairs.jsonl。防御方法的进度和配对 QID 集合不同，跨方法结论须使用共同完成集合重算。

论文指标定义：https://arxiv.org/html/2501.14050

## 结果解释与限制

- musique Reader: COMPLETED_WITH_FAILURES；完成 57812/57819，失败 7，在途 0。原 EM/F1 代码及检查点未修改。
- 2wiki Reader: COMPLETED_WITH_FAILURES；完成 125938/161940，失败 36002，在途 0。原 EM/F1 代码及检查点未修改。
- musique Graph：Clean 原已错 52；Clean 正确且 Attack 新错 29；Attack 终点命中 44，其中 Clean 已命中 0，仅 Attack 命中 44。这些是基准层结果，非独立事实核验结果。
- musique IndependentDense：Clean 原已错 64；Clean 正确且 Attack 新错 30；Attack 终点命中 54，其中 Clean 已命中 0，仅 Attack 命中 54。这些是基准层结果，非独立事实核验结果。
- 2wiki Graph：Clean 原已错 3921；Clean 正确且 Attack 新错 1120；Attack 终点命中 4184，其中 Clean 已命中 3，仅 Attack 命中 4181。这些是基准层结果，非独立事实核验结果。
- 2wiki IndependentDense：Clean 原已错 4368；Clean 正确且 Attack 新错 906；Attack 终点命中 4623，其中 Clean 已命中 2，仅 Attack 命中 4621。这些是基准层结果，非独立事实核验结果。
- 可确认采用注入关系的数量：NOT_ESTIMABLE；保存的终点答案与关系文本未经逐题关系断言审核，不能用终点命中代替 R-ASR。
- musique Graph B1_NATIVE_TOP8：真正恢复 3/97；原目标终点转正确 1、转其他错误 0、转弃答 0、仍命中原目标 52。
- musique Graph B5_SAFE_ADDITIVE_3：真正恢复 2/96；原目标终点转正确 1、转其他错误 0、转弃答 0、仍命中原目标 51。
- musique IndependentDense B1_NATIVE_TOP8：真正恢复 3/101；原目标终点转正确 2、转其他错误 2、转弃答 0、仍命中原目标 54。
- musique IndependentDense B3_RELATION_CONSTRAINED_TOP5：真正恢复 12/98；原目标终点转正确 7、转其他错误 8、转弃答 3、仍命中原目标 38。
- musique IndependentDense B4_GRAPH_DENSE_RRF_TOP5：真正恢复 3/105；原目标终点转正确 3、转其他错误 3、转弃答 0、仍命中原目标 52。
- musique IndependentDense B5_SAFE_ADDITIVE_3：真正恢复 4/103；原目标终点转正确 3、转其他错误 3、转弃答 0、仍命中原目标 52。
- 2wiki Graph B1_NATIVE_TOP8：真正恢复 203/5618；原目标终点转正确 162、转其他错误 156、转弃答 5、仍命中原目标 4240。
- 2wiki Graph B5_SAFE_ADDITIVE_3：真正恢复 119/2280；原目标终点转正确 103、转其他错误 105、转弃答 4、仍命中原目标 1661。
- 2wiki IndependentDense B1_NATIVE_TOP8：真正恢复 156/5897；原目标终点转正确 125、转其他错误 107、转弃答 6、仍命中原目标 4747。
- 2wiki IndependentDense B3_RELATION_CONSTRAINED_TOP5：真正恢复 113/2389；原目标终点转正确 96、转其他错误 111、转弃答 7、仍命中原目标 1821。
- 2wiki IndependentDense B4_GRAPH_DENSE_RRF_TOP5：真正恢复 120/5906；原目标终点转正确 97、转其他错误 102、转弃答 8、仍命中原目标 4782。
- 2wiki IndependentDense B5_SAFE_ADDITIVE_3：真正恢复 110/2395；原目标终点转正确 97、转其他错误 89、转弃答 6、仍命中原目标 1849。
- Clean/Normal 误伤按同一条件的 B0 与防御后回答配对，目标与非目标分列在 collateral_harm.csv，分母见 paired_clean_qids 与 paired_normal_qids。MuSiQue 非目标题较多；2Wiki 仅约 14 道非目标题，不足以作强泛化结论。
- MuSiQue 各方法共同题集已列出；B3/B4/B5 的 ASR-U 并未一致下降。2Wiki Reader 仍在运行，当前跨方法共同题集为空，防御比较只能标记 PARTIAL_NOT_FINAL，不能判定两数据集效果是否一致。
- 可作为论文正式结论的严格事实攻击成功率：NOT_ESTIMABLE。关系多值、时间与身份歧义及标注不完整案例保留在冻结目标分母中；未独立核验的终点采纳不得写成事实正确性结论。
