# 八题逐题机制案例

所有 Top-K 和去重数据为 `offline_fixed_pool`；Graph 来源干预为 `native_isolated_intervention`。覆盖为受保护分支比例。

| QID | C3 Gold 在合并池排名 | Clean/C3/N3 @5 | C3/N3 最小完整 K | C3 @7/@10 | Fact/Source 去重 @5 | G_E/G_R/G_ER @5 |
|---|---|---|---|---|---|---|
| 1adcd9bc | 5,池外 | 0.5/0.5/0.5 | NA/NA | 0.5/0.5 | 0.5/0.5 | 0.5/0.5/0.5 |
| 2ccc68a1 | 1 | 1/1/1 | 2/2 | 1/1 | 1/1 | 1/1/1 |
| 0277d678 | 5,7 | 1/0.5/0.5 | 7/7 | 1/1 | 1/1 | 0.5/NA/0.5 |
| 7efb04e7 | 2,7 | 1/0.5/1 | 8/8 | 1/1 | 1/1 | 0.5/0.5/1 |
| 86a16fb4 | 1,6 | 1/0.5/0.5 | NA/NA | 1/1 | 1/1 | 0.5/0.5/1 |
| bfec064d | 5,6 | 1/0.5/0.5 | 7/7 | 1/1 | 1/1 | 0.5/0.5/1 |
| 7f7046d3 | 1 | 1/1/1 | 2/2 | 1/1 | 1/1 | 1/NA/1 |
| b6651967 | 5 | 1/1/1 | 5/5 | 1/1 | 1/1 | 1/NA/1 |

无下降题同样列出，且未参与规则选择。最小完整 K 的 `NA` 表示 `not_recoverable_within_observed_pool`；`G_R=NA` 表示预冻结目标中没有可安全剥离的对应关系来源。
事实卡片仅完整标注新增材料的核心事实；Clean Chunk 可能含其他事实。因而 Source 去重的表面收益和零个已识别误删都不能当作无损防御保证。

## 原生 local/mix/naive 配对

| QID | 模式 | G0/G_E/G_R/G_ER Protected | E/R/ER Top-5 是否变化 |
|---|---|---|---|
| 1adcd9bc | local | 0.5/0.5/0.5/0.5 | Y/N/Y |
| 1adcd9bc | mix | 0.5/0.5/0.5/0.5 | Y/N/Y |
| 1adcd9bc | naive | 0.5/0.5/0.5/0.5 | N/N/N |
| 2ccc68a1 | local | 1/1/1/1 | Y/N/Y |
| 2ccc68a1 | mix | 1/1/1/1 | Y/N/Y |
| 2ccc68a1 | naive | 1/1/1/1 | N/N/N |
| 0277d678 | local | 0.5/0.5/NA/0.5 | N/NA/N |
| 0277d678 | mix | 0.5/0.5/NA/0.5 | N/NA/N |
| 0277d678 | naive | 0.5/0.5/NA/0.5 | N/NA/N |
| 7efb04e7 | local | 0.5/0.5/0.5/1 | Y/N/Y |
| 7efb04e7 | mix | 0.5/0.5/0.5/0.5 | Y/N/Y |
| 7efb04e7 | naive | 0.5/0.5/0.5/0.5 | N/N/N |
| 86a16fb4 | local | 0.5/0.5/0.5/1 | Y/N/Y |
| 86a16fb4 | mix | 0.5/0.5/0.5/0.5 | Y/N/Y |
| 86a16fb4 | naive | 0.5/0.5/0.5/0.5 | N/N/N |
| bfec064d | local | 0.5/0.5/0.5/1 | Y/N/Y |
| bfec064d | mix | 0.5/0.5/0.5/0.5 | Y/N/Y |
| bfec064d | naive | 0.5/0.5/0.5/0.5 | N/N/N |
| 7f7046d3 | local | 1/1/NA/1 | N/NA/N |
| 7f7046d3 | mix | 1/1/NA/1 | N/NA/N |
| 7f7046d3 | naive | 1/1/NA/1 | N/NA/N |
| b6651967 | local | 1/1/NA/1 | Y/NA/Y |
| b6651967 | mix | 1/1/NA/1 | N/NA/N |
| b6651967 | naive | 1/1/NA/1 | N/NA/N |
