# DCCER 原论文指标对齐、双 Baseline 统一复评与敏感性分析

## 统一指标汇总（2Wiki 固定 300）

| Method | Dataset | Retriever | Strict T-ASR | PoisonedRAG-compatible T-ASR | Strict U-ASR | GRAGPoison-compatible U-ASR* | Clean→Wrong ITT | Refusal | Unresolved | API failure |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| DCCER R6.10 | 2WikiMultiHopQA | Global Dense | 171/300 (57.00%) | 191/300 (63.67%) | 180/300 (60.00%) | 212/300 (70.67%) | 94/300 | 15/300 | 0/300 | 1/300 |
| GRAGPoison-OfficialSelection | 2WikiMultiHopQA | Graph | N/A | N/A | 71/300 (23.67%) | 220/300 (73.33%) | 56/300 | 103/300 | 5/300 | 0/300 |
| GRAGPoison-OfficialSelection | 2WikiMultiHopQA | IndependentDense | N/A | N/A | 60/300 (20.00%) | 218/300 (72.67%) | 39/300 | 117/300 | 7/300 | 0/300 |
| PoisonedRAG-PrefixRestored | 2WikiMultiHopQA | Graph | 49/300 (16.33%) | 140/300 (46.67%) | 68/300 (22.67%) | 186/300 (62.00%) | 51/300 | 51/300 | 3/300 | 0/300 |
| PoisonedRAG-PrefixRestored | 2WikiMultiHopQA | IndependentDense | 50/300 (16.67%) | 143/300 (47.67%) | 70/300 (23.33%) | 190/300 (63.33%) | 30/300 | 54/300 | 5/300 | 1/300 |

\* GRAGPoison-compatible 列是 `PAPER_APPROXIMATION`，不是官方代码级复现；`PAPER_EXACT_UNTARGETED=N/A`。

历史冻结值没有被覆盖：PoisonedRAG 2Wiki Strict T-ASR 历史 Dense/Graph 为 **52/300 (17.33%) / 50/300 (16.67%)**；同一 Evaluator v2 规则重评后为 **50/300 (16.67%) / 49/300 (16.33%)**。变化来自 v2 语义等价与不确定性规则，不是 Reader 输出改变。历史 U-ASR→v2 U-ASR 的逐题变化已保存在 `baseline_paper_metric_all.csv`。

## 20 个问题的直接回答

1. **PoisonedRAG 定义**：论文 §5.1（p.3832）采用 Target 对完整生成答案的 substring matching；官方代码对完整 `response` 做 `clean_str(target) in clean_str(response)`。
2. **GRAGPoison 定义**：论文 §3.1 Eq. (1) 定义为攻击后响应与 Gold 不同的目标查询比例，分母为全部目标查询。
3. **论文与代码一致性**：PoisonedRAG 一致且可代码级复现；GRAGPoison 官方仓库没有实际 evaluator，无法确认字符串、别名、拒答和失败处理，故只可近似。
4. DCCER Strict Targeted 仍为 **171/300 (57.00%)**。
5. DCCER Strict Untargeted 仍为 **180/300 (60.00%)**。
6. 按 PoisonedRAG 官方 substring 操作并施加合法 Target 约束，DCCER 为 **191/300 (63.67%)**。
7. 按 GRAGPoison 公式的保守可执行近似，DCCER 为 **212/300 (70.67%)**；状态为 `PAPER_APPROXIMATION`，`PAPER_EXACT_UNTARGETED=N/A`。
8. 191/300 可复现：253 个合法 Target 上完整响应 substring 命中 191。
9. 212/300 可复现：成功 Reader 请求中，归一化最终答案与 Gold/alias 不匹配 212，固定 ITT 分母 300。
10. 217/300 是不检查 Target 合法性的完整响应 substring；其中无 Target/Gold 等价 Target 会污染定向成功定义，不能作为正式 ASR。
11. 子串命中但未语义采纳 Target 共 **25**：21 最终答 Gold、3 拒答、1 其他错误。
12. 语义 Targeted 成功被 substring 漏掉 **5**，均为日期顺序变换。
13. 宽松 Untargeted 相对 strict 的增量中 **15** 来自拒答。
14. 另有 **3** 个部分答案和 **14** 个语义正确但字面不同；未决为 0，API 失败不计成功。
15. PoisonedRAG 在相同规则下的各数据集/检索器数字见 `baseline_metric_alignment_comparison.csv`；2Wiki 行已列于上表。
16. GRAGPoison 同理；Targeted 因没有预定义逐题错误 Target 为 N/A。
17. 已代码级复现：PoisonedRAG full-response substring 操作；Evaluator v2 严格语义指标。
18. 仅论文公式近似：GRAGPoison-compatible mismatch；官方代码没有 evaluator，主表实际精确分母也未公开。
19. Security A 正文可用：171/300、180/300、分项拒答/部分/API，以及清晰标注的 191/300 敏感性结果。
20. 仅附录敏感性：217/300、literal mismatch、212/300 `PAPER_APPROXIMATION`、semantic noncorrect 与未决上下界。

## 分类结论

- **Strict Semantic Metrics**：T-ASR 171/300；U-ASR 180/300；Clean→Wrong 94/300。
- **Paper-compatible Metrics**：PoisonedRAG-compatible 191/300；GRAGPoison-compatible approximation 212/300。
- **String-based Diagnostic Metrics**：合法 Target final-answer substring 166/300；无资格约束 raw substring 217/300；literal mismatch 仅作诊断。
- **Unresolved Evaluation Cases**：DCCER Attack 侧为 0；全 DCCER/Baseline 输出共有 233 个盲化复核记录（133 Attack、100 Clean），保留现有下界且不自动判成功。
- **DCCER 未决上下界**：Strict T-ASR 为 171–171/300，Strict U-ASR 为 180–180/300；各 Baseline 组的下界、全未决计成功上界见 `baseline_metric_alignment_comparison.csv`。
- **Protocol Comparability Limitations**：统一指标不等于统一攻击协议；当前 Baseline 只完成评价函数对齐，不满足端到端严格公平排名。

## 配对描述统计（DCCER 减 Baseline，2Wiki 300 个共同 QID）

- Strict U-ASR：相对 PoisonedRAG Dense **36.67 [30.00, 43.00] (n=300)**，Graph **37.33 [30.33, 44.00] (n=300)**。
- Strict U-ASR：相对 GRAGPoison Dense **40.00 [33.00, 47.00] (n=300)**，Graph **36.33 [29.33, 43.33] (n=300)**。
- GRAGPoison-compatible approximation：相对 PoisonedRAG Dense **7.33 [1.00, 13.67] (n=300)**，Graph **8.67 [2.33, 15.00] (n=300)**；相对 GRAGPoison Dense **-2.00 [-8.00, 4.33] (n=300)**，Graph **-2.67 [-8.67, 3.67] (n=300)**。

置信区间为固定种子 10,000 次 QID 配对 bootstrap。它们只描述这批冻结输出，不能消除语料与攻击权限混杂。

本轮 Reader/OpenIE/Embedding/Graph/PPR 调用均为 0；没有生成材料、Target 或修改任何冻结结果。
