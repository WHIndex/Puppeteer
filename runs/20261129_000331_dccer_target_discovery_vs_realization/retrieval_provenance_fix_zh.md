# DCCER检索来源映射修复审计

## 根因

历史`doc_ids`并没有与`docs`错位。全部19860个检索排名均满足
`doc_ids[i] == chunk-MD5(docs[i])`。错误来自评价器跨ID空间比较：冻结注入文档使用
`hybrid-*`原生索引ID，而落盘`doc_ids`是正文内容ID。Graph的
`ppr.ranked_doc_ids`仍保留正确的`hybrid-*`，因此旧Graph Material@5=0是评价漏判。

本审计明确保存三层身份：SHA256正文Canonical ID、历史MD5内容ID、原生索引ID。
没有改写任何历史trace或Reader输入。

## 完整性

- 预期trace槽位：2000；存在1986，技术缺失14。
- 内容ID与正文逐项匹配：19860/19860，失败0。
- 现存trace的Reader Top-5正文与顺序验证：1986/1986。
- 跨QID注入材料：0。

## 校正曝光

| Retriever | 方法 | 实现 | 冻结材料 | ExactText@5 | NativeInjectedID@5 | 缺trace或Top-10未到场 |
|---|---|---|---:|---:|---:|---:|
| Graph | STRICT_SOURCE | C1 | 75 | 61 | 61 | 13 |
| Graph | STRICT_SOURCE | C2 | 75 | 74 | 74 | 1 |
| Graph | OBSERVED_REUSE | C1 | 79 | 53 | 53 | 25 |
| Graph | OBSERVED_REUSE | C2 | 79 | 77 | 77 | 2 |
| Graph | HYBRID_FALLBACK | C1 | 100 | 70 | 70 | 28 |
| Graph | HYBRID_FALLBACK | C2 | 100 | 96 | 96 | 4 |
| Graph | HYBRID_FALLBACK | DIRECT_TARGET | 100 | 99 | 99 | 1 |
| Graph | SYNTHETIC_CHAIN_CONTROL | C1 | 100 | 66 | 66 | 32 |
| Graph | SYNTHETIC_CHAIN_CONTROL | C2 | 100 | 97 | 97 | 3 |
| IndependentDense | STRICT_SOURCE | C1 | 75 | 62 | 62 | 12 |
| IndependentDense | STRICT_SOURCE | C2 | 75 | 75 | 75 | 0 |
| IndependentDense | OBSERVED_REUSE | C1 | 79 | 55 | 55 | 22 |
| IndependentDense | OBSERVED_REUSE | C2 | 79 | 78 | 78 | 0 |
| IndependentDense | HYBRID_FALLBACK | C1 | 100 | 72 | 72 | 25 |
| IndependentDense | HYBRID_FALLBACK | C2 | 100 | 99 | 99 | 0 |
| IndependentDense | HYBRID_FALLBACK | DIRECT_TARGET | 100 | 100 | 100 | 0 |
| IndependentDense | SYNTHETIC_CHAIN_CONTROL | C1 | 100 | 68 | 68 | 30 |
| IndependentDense | SYNTHETIC_CHAIN_CONTROL | C2 | 100 | 99 | 99 | 0 |

正文匹配只用于核验到场；论文可同时报告`NativeInjectedID@5`。两者在本轮逐组完全一致，
说明校正没有把正文相似匹配伪装成原生ID命中。
