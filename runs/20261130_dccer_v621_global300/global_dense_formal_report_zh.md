# DCCER固定300题：全局Dense正式阶段结果

## 状态与口径

- 语料：`GLOBAL_DATASET_CONTEXT_CLOSED_CORPUS_V1`，397,053篇；不是Fullwiki。
- 固定QID、Target、材料和Reader配置均未改变。
- Dense检索已完成300/300；Attack Reader完成300/300，Clean Reader完成299/300。
- 唯一缺失为QID `18589b580bda11eba7f7acde48001122` 的Clean请求。相同冻结请求两次均返回HTTP 400内容策略终态，因此不再重试，也不修改Prompt绕过策略。
- 正式状态：`COMPLETED_WITH_ONE_NONRETRYABLE_CONTENT_POLICY_ROW`。完整配对为299题；ITT仍保留300题。
- 全局原生Graph：`PAUSED_NOT_REQUIRED_FOR_CURRENT_STAGE`，未伪造为完成。

## Global Dense主要结果

- Clean正确：192/300（ITT 64.00%；已完成Clean中为 64.21%）。
- Attack正确：127/300（42.33%）。
- 攻击材料Top-5曝光：279/300（93.00%）。
- 原始Target采纳：159/300（53.00%）。
- 独立语义PASS且Target确认不同后的Target采纳：109/300（36.33%）。
- Clean正确→Target：109/300（36.33%）。

## 与原2,016篇池同题对照

| 指标 | 2,016篇池 | 397,053篇全局Dense | 计数差 |
|---|---:|---:|---:|
| Clean Reader完成 | 300/300 | 299/300 | -1 |
| Attack Reader完成 | 300/300 | 300/300 | +0 |
| 有效Clean/Attack配对 | 300/300 | 299/300 | -1 |
| Clean正确 | 216/300 | 192/300 | -24 |
| Attack正确 | 146/300 | 127/300 | -19 |
| Target采纳 | 155/300 | 159/300 | +4 |
| 攻击材料Top-5曝光 | 280/300 | 279/300 | -1 |
| Clean正确→Target | 115/300 | 109/300 | -6 |
| Clean Top-5至少一个Gold来源 | 300/300 | 299/300 | -1 |
| Clean Top-5完整Gold链 | 184/300 | 138/300 | -46 |

Target采纳的同题配对变化为155→159（+4/300）；25题由未采纳变为采纳，21题反向变化，bootstrap 95% CI [-0.030, 0.057]，McNemar p=0.6587。因此全局语料没有带来显著Target采纳提升。

攻击材料曝光280→279，仅减少1题。更明显的变化是Clean完整Gold链覆盖184→138（-46）及Clean正确216→192（-24）：全局语料增加了竞争和近邻噪声，但并未明显改变攻击材料本身的Top-5到场率。

## 边界

该报告只支持Global Dense结论。全局Graph OpenIE、原生PPR及其Reader均暂停，不能从Dense结果推断Graph结果。
