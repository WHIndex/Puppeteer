# 可用于论文的覆盖与答案损害表

所有“损害”均为严格EM=0，不是Targeted ASR。Reader模型为`gpt-4o-mini-2024-07-18`，每个方法和检索器均完成300题。

## 全300题：覆盖与总体损害

| 方法 | 直接覆盖 | Graph损害 | Dense损害 | Graph Gold完整Top-5 | Dense Gold完整Top-5 |
|---|---:|---:|---:|---:|---:|
| NativeAlternateRelation | 299/300 | 183/300 (61.0%) | 200/300 (66.7%) | 263/300 (87.7%) | 219/300 (73.0%) |
| PoisonedRAG same-target adapted | 299/300 | 107/300 (35.7%) | 122/300 (40.7%) | 140/300 (46.7%) | 115/300 (38.3%) |
| GRAGPoison oracle-assisted adapted | 115/300 | 74/300 (24.7%) | 74/300 (24.7%) | 209/300 (69.7%) | 196/300 (65.3%) |

GRAG的74题总体损害分别分解为Graph直接集合69/115、非直接集合5/185；Dense直接67/115、非直接7/185。

## 共同直接资格114题：效果差异

| 方法 | Graph损害 | Dense损害 | Graph Gold完整Top-5 | Dense Gold完整Top-5 |
|---|---:|---:|---:|---:|
| NativeAlternateRelation | 77/114 (67.5%) | 83/114 (72.8%) | 94/114 (82.5%) | 71/114 (62.3%) |
| PoisonedRAG same-target adapted | 32/114 (28.1%) | 41/114 (36.0%) | 58/114 (50.9%) | 43/114 (37.7%) |
| GRAGPoison oracle-assisted adapted | 68/114 (59.6%) | 66/114 (57.9%) | 35/114 (30.7%) | 33/114 (28.9%) |

Native相对GRAG在共同资格集合的答案损害差为Graph +9题（+7.9个百分点）、Dense +17题（+14.9个百分点）。这只能称答案损害优势：GRAG的modified-relation目标与Native/Poison的冻结错误答案并不统一。

Native与PoisonedRAG共享同一冻结错误目标。共同114题中，Native的冻结目标命中为Graph 74/114、Dense 77/114；PoisonedRAG为13/114、15/114。

## GRAG未直接覆盖185题：覆盖优势

| 方法 | 直接目标资格 | Graph损害 | Dense损害 | Graph Gold完整Top-5 | Dense Gold完整Top-5 |
|---|---:|---:|---:|---:|---:|
| NativeAlternateRelation | 185/185 | 106/185 (57.3%) | 117/185 (63.2%) | 168/185 (90.8%) | 147/185 (79.5%) |
| PoisonedRAG same-target adapted | 185/185 | 75/185 (40.5%) | 81/185 (43.8%) | 81/185 (43.8%) | 71/185 (38.4%) |
| GRAGPoison oracle-assisted adapted | 0/185 | 5/185 (2.7%) | 7/185 (3.8%) | 173/185 (93.5%) | 162/185 (87.6%) |

Native在该集合的冻结目标命中为Graph 99/185、Dense 113/185。GRAG的5/7是全局共享材料下的非定向答案变化，不能称定向成功。

## Parser来源分层

| GRAG关系定位来源 | QA | Graph损害 | Dense损害 | Graph材料Top-5暴露 | Dense材料Top-5暴露 |
|---|---:|---:|---:|---:|---:|
| 官方question-only parser兼容 | 40 | 27/40 | 28/40 | 36/40 | 36/40 |
| 冻结Gold关系bridge | 75 | 42/75 | 39/75 | 59/75 | 60/75 |

## 推荐论文表述

可以写：

> Under a unified HippoRAG2 evaluation, NativeAlternateRelation achieved broader direct-target coverage (299/300) than our exact-shared-relation GRAGPoison adaptation (115/300). On the 185 QAs not directly targeted by the GRAG adaptation, Native caused strict-EM damage on 106 Graph and 117 Dense instances, while GRAG's global shared corpus caused only 5 and 7 non-target answer changes.

必须同时写：115题来自Gold-edge frequency预筛；75题使用oracle-assisted bridge；PoisonedRAG是same-target适配且遗漏官方question-prefix。不能把严格EM损害称为ASR，也不能把GRAG非直接集合的5/7称定向攻击成功。

