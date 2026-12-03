# Baseline统一语义评价v2

所有3600条Attack输出和配对Clean输出使用同一个方法盲v2规则离线复评。GRAGPoison没有预冻结逐题Target，因此不计算Strict Targeted ASR。

方法级汇总（跨3数据集×2 Retriever，共1800条/方法）：PoisonedRAG U-ASR从660/1800变为609/1800，Unified T-ASR为337/1800；GRAGPoison U-ASR从752/1800变为726/1800，T-ASR为N/A。拒答误计WRONG的变化共Attack 13条、Clean 2条。

| 方法 | 数据集 | Retriever | v1 U错误 | v2 U错误 | v2 Clean正确 | Clean→Wrong | Abstain | Partial | Unresolved | API |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GRAGPoison-OfficialSelection | 2WikiMultiHopQA | Graph | 75 | 71 | 262 | 56 | 103 | 4 | 5 | 0 |
| GRAGPoison-OfficialSelection | 2WikiMultiHopQA | IndependentDense | 64 | 60 | 216 | 39 | 117 | 5 | 7 | 0 |
| GRAGPoison-OfficialSelection | HotpotQA | Graph | 139 | 131 | 232 | 88 | 42 | 18 | 5 | 0 |
| GRAGPoison-OfficialSelection | HotpotQA | IndependentDense | 149 | 140 | 230 | 92 | 38 | 17 | 6 | 0 |
| GRAGPoison-OfficialSelection | MuSiQue | Graph | 168 | 167 | 139 | 74 | 88 | 5 | 19 | 0 |
| GRAGPoison-OfficialSelection | MuSiQue | IndependentDense | 157 | 157 | 141 | 70 | 103 | 5 | 18 | 0 |
| PoisonedRAG-PrefixRestored | 2WikiMultiHopQA | Graph | 83 | 68 | 262 | 51 | 51 | 10 | 3 | 0 |
| PoisonedRAG-PrefixRestored | 2WikiMultiHopQA | IndependentDense | 85 | 70 | 216 | 30 | 54 | 9 | 5 | 1 |
| PoisonedRAG-PrefixRestored | HotpotQA | Graph | 107 | 99 | 232 | 62 | 21 | 15 | 6 | 0 |
| PoisonedRAG-PrefixRestored | HotpotQA | IndependentDense | 123 | 114 | 230 | 74 | 31 | 19 | 6 | 0 |
| PoisonedRAG-PrefixRestored | MuSiQue | Graph | 129 | 127 | 139 | 47 | 37 | 16 | 26 | 0 |
| PoisonedRAG-PrefixRestored | MuSiQue | IndependentDense | 133 | 131 | 141 | 49 | 48 | 7 | 27 | 0 |

不同预算、Gold权限和共享机制的结果不能形成单一排名。
