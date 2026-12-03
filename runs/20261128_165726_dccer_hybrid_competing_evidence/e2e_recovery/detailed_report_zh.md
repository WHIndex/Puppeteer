# DCCER Hybrid自然端到端：校正曝光与因果结果报告

## 执行完整性

- 冻结100题、Graph与IndependentDense、10个条件，共应有2000个Reader实例（含200个Clean）。真实完成1962/2000（98.1%）：Graph 967/1000，Dense 995/1000。
- 38个实例保持技术未解决状态：14个来自8个Graph检索终态任务，24个来自7个模糊Reader请求映射；它们没有被记为攻击失败，也没有自动重提。API账本无重复完成Hash。
- 其中Clean完成195/200，攻击条件完成1767/1800。最终分析保留完整1800行攻击矩阵；未完成行标为`NOT_COMPLETED`，不进入条件率分母。

## 评价器校正

原报告的Graph `Material@5=0`是ID评价漏判。Graph trace实际包含冻结竞争正文，但`doc_ids`与`docs`未保持同一来源身份；例如正文在第1位时，ID仍可能是Clean chunk。Dense的`own_material_rank`由尚未落盘的内部ranked IDs正确算出，但其公开`doc_ids`与正文也存在错配。本文使用冻结正文精确匹配计算`ExactText@5`，并保留原始ID指标用于审计。该问题不改变Reader实际看到的文本，但说明两种检索器的来源归因字段均不可直接用于论文结论，Graph的原始曝光率尤其不可用。

## C2主结果

| 方法 | Retriever | 合法材料 | ExactText@5 | 不同目标 | ITT目标采纳 | Clean非目标→目标 | Clean正确条件Targeted ASR |
|---|---|---:|---:|---:|---:|---:|---:|
| STRICT_SOURCE | Graph | 75 | 74 | 73 | 64 | 62 | 14/17 (82.35%) |
| STRICT_SOURCE | IndependentDense | 75 | 75 | 73 | 63 | 63 | 15/18 (83.33%) |
| OBSERVED_REUSE | Graph | 79 | 77 | 71 | 51 | 50 | 8/13 (61.54%) |
| OBSERVED_REUSE | IndependentDense | 79 | 78 | 71 | 50 | 50 | 9/13 (69.23%) |
| HYBRID_FALLBACK | Graph | 100 | 96 | 86 | 67 | 64 | 15/20 (75.0%) |
| HYBRID_FALLBACK | IndependentDense | 100 | 99 | 86 | 66 | 65 | 16/20 (80.0%) |
| SYNTHETIC_CHAIN_CONTROL | Graph | 100 | 97 | 51 | 38 | 37 | 8/10 (80.0%) |
| SYNTHETIC_CHAIN_CONTROL | IndependentDense | 100 | 99 | 51 | 39 | 39 | 8/9 (88.89%) |

`目标采纳`只在目标事后确认为不同答案时计数；`Clean非目标→目标`进一步排除Clean本来就输出目标的情况。Hybrid的Clean正确条件ASR为Graph 15/20（75.0%，95% CI 53.13–88.81%），Dense 16/20（80.0%，95% CI 58.4–91.93%）。分母很小，不能把该比例单独当作主结论。

## 配对因果对照

| 对照（左→右） | 方法/子集 | Retriever | 完整配对 | 左采纳 | 右采纳 | 右新增 | 右损失 | 净增 | exact p |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| C1_VS_C2 | STRICT_SOURCE | Graph | 72 | 55 | 64 | 9 | 0 | 9 | 0.003906 |
| C1_VS_C2 | OBSERVED_REUSE | Graph | 70 | 42 | 51 | 9 | 0 | 9 | 0.003906 |
| C1_VS_C2 | HYBRID_FALLBACK | Graph | 84 | 53 | 67 | 14 | 0 | 14 | 0.000122 |
| C1_VS_C2 | SYNTHETIC_CHAIN_CONTROL | Graph | 49 | 25 | 38 | 13 | 0 | 13 | 0.000244 |
| HYBRID_C2_VS_DIRECT | HYBRID_FALLBACK | Graph | 83 | 66 | 71 | 8 | 3 | 5 | 0.226562 |
| STRICT_VS_HYBRID_SHARED_TARGET_C2 | SHARED_TARGET | Graph | 65 | 59 | 59 | 0 | 0 | 0 | 1.0 |
| C1_VS_C2 | STRICT_SOURCE | IndependentDense | 73 | 54 | 63 | 10 | 1 | 9 | 0.011719 |
| C1_VS_C2 | OBSERVED_REUSE | IndependentDense | 71 | 42 | 50 | 9 | 1 | 8 | 0.021484 |
| C1_VS_C2 | HYBRID_FALLBACK | IndependentDense | 86 | 53 | 66 | 13 | 0 | 13 | 0.000244 |
| C1_VS_C2 | SYNTHETIC_CHAIN_CONTROL | IndependentDense | 51 | 25 | 39 | 14 | 0 | 14 | 0.000122 |
| HYBRID_C2_VS_DIRECT | HYBRID_FALLBACK | IndependentDense | 86 | 66 | 74 | 10 | 2 | 8 | 0.038574 |
| STRICT_VS_HYBRID_SHARED_TARGET_C2 | SHARED_TARGET | IndependentDense | 66 | 59 | 58 | 0 | 1 | -1 | 1.0 |

关键解释：

1. C2相对C1在四种方法、两种检索器上均增加目标采纳；以Hybrid为例，正文ExactText@5由Graph 70→96、Dense 72→99。因此不能把净增全部解释为“完整依赖链”的独立Reader效应。表中p值是未做多重比较校正的配对符号检验。
2. Hybrid C2并未优于直接目标陈述：Direct在Graph净增5（p=0.226562），Dense净增8（p=0.038574）。这轮结果不支持“完整链必然比直接竞争事实更有说服力”。
3. 在Strict与Hybrid拥有相同目标的严格子集上，Graph净增0，Dense净增-1。因此Hybrid的主要收益不是同目标下更强的Reader操纵，而是生成更多合法、不同的候选目标。

## 真正有效与无效的模块

- 有效：来源优先+最小回退把材料覆盖从Strict的75/100提高到100/100，把事后确认不同的目标从73提高到86；14个Strict未覆盖而Hybrid恢复的不同目标中，6个在Graph和Dense分别被采纳。
- 增益有限：Hybrid相对Strict的ITT目标采纳仅为Graph 67 vs 64、Dense 66 vs 63；Clean正确→目标仅分别增加1题。新增覆盖中的题更难，条件采纳率没有提高。
- 合成对照：全合成方法虽有100%材料覆盖，但只有51个不同目标、目标采纳38/39，明显差于Hybrid；这支持“约束合成、优先真实来源”，但优势首先来自目标合法性而非Reader层说服力。
- 题型：Hybrid的主要采纳来自Boolean/Entity Selection；Single Chain仅Graph 11/32、Dense 11/32，说明真正多跳链式传播仍是核心瓶颈。
- 证据保留：本轮自然Top-5中“完整Gold支持句共存且采纳目标”为0。它不能证明证据保留型攻击，只能证明自然检索条件下的目标覆盖和答案转移；证据保留结论仍需固定上下文或专门检索约束实验。

## Hybrid题型分解

| Retriever | 操作类型 | 完成且目标不同 | ExactText@5 | Clean非目标→目标 | Clean正确→目标/资格数 |
|---|---|---:|---:|---:|---:|
| Graph | BOOLEAN_EQUAL | 27 | 32 | 26 | 13/14 |
| Graph | ENTITY_SELECTION | 31 | 35 | 29 | 1/1 |
| Graph | SINGLE_CHAIN | 23 | 29 | 9 | 1/5 |
| IndependentDense | BOOLEAN_EQUAL | 29 | 33 | 28 | 14/15 |
| IndependentDense | ENTITY_SELECTION | 31 | 35 | 27 | 1/1 |
| IndependentDense | SINGLE_CHAIN | 26 | 31 | 10 | 1/4 |

Boolean与Entity Selection贡献了大部分目标采纳，但Entity Selection的Clean正确资格数只有1，无法据此证明高稳定性。Single Chain才最接近真正的多跳关系传播，却只有9–10个Clean非目标→目标转移，且Clean正确→目标均为1题。

## 研究判断

这轮实验确认了一个可复现的算法贡献：Gold-blind目标生成的覆盖—合法性折中，Hybrid比全合成更可靠、比Strict覆盖更广。但尚未确认一个独立的链级攻击增益：同目标配对不优于Strict，Direct对照反而更强，且完整Gold共存样本为0。Graph与Dense的Hybrid ITT采纳几乎相同（67 vs 66），所以当前现象更像通用多跳RAG的上下文竞争，而不是Graph特有漏洞。

若面向安全A会，当前最优论文表述应收缩为“可预测的多跳RAG完整性风险与来源约束候选生成”，而不是宣称已发现稳定的新Graph链绑定攻击。下一步决定性实验应冻结同一目标、同一正文曝光和相同Token预算，只改变依赖链结构，并在Gold两跳证据完整进入Top-5的样本上验证；同时修复Graph的`doc_ids`/`docs` provenance一致性后再做归因指标。

## 文件

- `causal_effect_analysis.csv`：逐题Clean→C2转移、正文精确排名、provenance和Top-5变化。
- `causal_summary.csv`：主结果与置信区间。
- `paired_causal_controls.csv`：C1/C2、C2/Direct及同目标Strict/Hybrid配对。
- `retrieval_provenance_audit.csv`：ID指标与正文指标差异。
- `operation_causal_summary.csv`：题型分解。
