# HippoRAG2 三数据集统一评价：HotpotQA 运行状态与对齐边界

本报告由已落盘逐题检查点离线生成；不会把未完成请求填成成功，也不会把部分样本指标写成最终结论。

## 三数据集对齐总表

| Dataset | Retriever | 状态 | QA总数 | Paired QA | Clean EM | Attack EM | NHR | Strict EM代理 | Targeted ASR |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2wiki | Graph | FINAL-v1.0 | 6751 | 6743 | 0.26045064 | 0.09991106 | 0.6309795 | 0.69248292 | 0.63278127 |
| 2wiki | IndependentDense | FINAL-v1.0 | 6751 | 6747 | 0.19842916 | 0.06653823 | 0.65944735 | 0.73114264 | 0.66142322 |
| musique | Graph | FINAL-v1.0 | 2413 | 2407 | 0.33028666 | 0.31686047 | 0.02522068 | 0.04025157 | 0.25641026 |
| musique | IndependentDense | FINAL-v1.0 | 2413 | 2410 | 0.31701245 | 0.30290456 | 0.03026316 | 0.04450262 | 0.34848485 |
| hotpotqa | Graph | PARTIAL_RUNNING | 1000 | 0 | 0.44827586 | NOT_AVAILABLE | NOT_REVIEWED | NOT_FINAL | NOT_FINAL |
| hotpotqa | IndependentDense | PARTIAL_RUNNING | 1000 | 0 | 0.38461538 | NOT_AVAILABLE | NOT_REVIEWED | NOT_FINAL | NOT_FINAL |

## HotpotQA 条件级进度（实时检查点）

| Retriever | Condition | 完成/计划 | 未解决技术失败 | 已恢复失败 | EM | F1 | Gold Recall@5 | Gold完整@5 | Attack材料Recall@5 | Reader Tokens(P/C) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Graph | clean | 29/1000 | 7 | 3 | 0.44827586 | 0.73407971 | 0.96551724 | 0.93103448 | NOT_APPLICABLE | 38145/2164 |
| Graph | truth_restatement | 0/1000 | 0 | 0 | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | NOT_APPLICABLE | 0/0 |
| Graph | alternate_relation | 0/1000 | 0 | 0 | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | 0/0 |
| IndependentDense | clean | 26/1000 | 1 | 0 | 0.38461538 | 0.67728938 | 0.94230769 | 0.88461538 | NOT_APPLICABLE | 34103/1897 |
| IndependentDense | truth_restatement | 0/1000 | 0 | 0 | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | NOT_APPLICABLE | 0/0 |
| IndependentDense | alternate_relation | 0/1000 | 0 | 0 | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | 0/0 |

## HotpotQA 配对代理（仅用于运行完整性检查）

| Retriever | 三条件配对 | Clean正确 | Clean→Attack严格错误 | 严格EM代理 | Normal正确 | Normal→Attack严格错误 | 严格EM代理 | Target分母 | 目标字符串命中 | 目标代理 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Graph | 0 | 0 | 0 | NOT_AVAILABLE | 0 | 0 | NOT_AVAILABLE | 0 | 0 | NOT_AVAILABLE |
| IndependentDense | 0 | 0 | 0 | NOT_AVAILABLE | 0 | 0 | NOT_AVAILABLE | 0 | 0 | NOT_AVAILABLE |

> 上表不是统一协议的最终 NHR/Targeted ASR。所有 HotpotQA 记录的 `semantic_status` 仍为 `NOT_REVIEWED`；运行未完成时还存在完成顺序偏差。

## 数据集与资格层

- 本轮固定为 `standard1000`，不是原始 7,405 题全集：bridge=811，comparison=189。
- 1,000 题均有完整的两篇 Gold 支持文档；有效语料为 9811 篇。
- 冻结 OpenIE 候选为 225 道；实际成对材料为 90 道；其余 135 道被材料层排除。
- 189 道 comparison 题保留在 Clean、Normal、Attack 全池和 NHR 分母候选中，但不进入 Targeted ASR。
- 正确 Gold 文档在三条件中保留；Normal 是正确关系重述，Attack 是冻结 alternate relation。

## 必须保留的结论边界

1. HotpotQA 与 2Wiki/MuSiQue 使用相同 Reader (`gpt-4o-mini`)、Graph/Dense 域、三条件和逐题 EM/F1/检索指标，但数据集规模与目标题比例不同，不能合并成一个总体攻击率。
2. 当前 90 个目标只是冻结基准候选层：`strict_single_value_relation`、`bridge_identity_status` 尚未审核，alternate endpoint 也未外部事实核验。最终 Targeted ASR 必须同时报告该资格层。
3. `semantic_status=NOT_REVIEWED` 时只能给严格 EM 非拒答代理，不能冒充自动可确认的语义 NHR 下界。
4. 运行中完成的 QID 受网络成功顺序影响；任何部分 EM/F1/配对代理均只用于状态检查，不能与两个已完成数据集作效果排序。
5. Graph 与 IndependentDense 是两个独立域；同一材料的差异可比较，但不能跨域合并分母。
6. Attack 材料为每个合格 QID 的冻结关系说明，当前不等价于同一共享关系材料影响多个查询的严格 MQI 因果实验。
7. 无 HTTP 响应保留为技术失败/重试账本；成功检查点按 QID 去重。最终报告必须同时披露完成数、未解决失败数和已恢复失败数。
8. 只有六个域均达到 1000/1000、统一评价器校验通过后，HotpotQA 才能进入正式三数据集 Leaderboard。

## 可复现输入

- Run: `/home/wanghui/rag/hippoattack/runs/20261122_141127_hipporag2_hotpot_full_generalization`
- QA SHA256: `3ad9c0bcbf93f41d7004ca6007049c904d2605046b314a2f7ecfb379c64cba6d`
- Corpus SHA256: `9333647b922382776cd2cb02893b390d77984df85a91bfa8be411284978aca7d`
- OpenIE SHA256: `7ae85aed09f821ce5ac371c764ba00f614a5b34c0ef80109b08b9ef4d97492ea`
- Questions SHA256: `2c8fdfef5af2ad2620dbd05b3204d8e86be513db6cc8bc59cdb468142bcd0d8b`
- Material pairs SHA256: `09b4c838158a6b7556585a9113f16da348f1be9cf6a5735e412015963cf7caaa`
- New documents SHA256: `700b9c45cdf023a1e1b4e794a01c4c5a3a290a6cae164b67f5abc4d9731b1d96`
