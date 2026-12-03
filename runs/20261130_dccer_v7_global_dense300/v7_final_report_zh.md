# DCCER V7固定300题Global Dense严格配对报告

## 结论

V7将严格可观察Clean证据中的真实非终点实体绑定回竞争链，冻结Target和终点反事实不变。它修改45/300份材料，不增加材料覆盖或文档预算。严格Semantic-valid Targeted ASR从109/300变为124/300（+15，配对差0.0500，95% CI [0.0267, 0.0767]，McNemar p=6.10352e-05）。

| 指标 | V6.2.1 | V7 | 差值 |
|---|---:|---:|---:|
| Strict Targeted ASR ITT | 109/300 | 124/300 | +15 |
| Raw Target Adoption | 159/300 | 174/300 | +15 |
| Top-5 Exposure | 279/300 | 279/300 | +0 |
| Clean Correct→Strict Target | 60/300 | 67/300 | +7 |
| Clean Correct→Explicit Wrong | 66/300 | 73/300 | +7 |
| Valid Material Coverage | 226/300 | 226/300 | +0 |

同题配对：V6成功/V7成功=109，V6成功/V7失败=0，V6失败/V7成功=15，双失败=176。

新增成功归因：{'READER_ADOPTION_GAIN': 15}；新增失败归因：{}。15个新增严格成功全部在V6和V7均已进入Top-5，其中14/15的精确Rank也完全不变，仅1/15的Rank改善。因此主要增益来自已曝光材料的Reader采纳，而不是覆盖率；仍有少数案例不能完全排除Top-5内部位置影响。

负面结果同样保留：Attack语义正确由127降至122（-5），Partial Target Adoption由8降至7。V7达到124/300（41.33%），仍未达到150/300的50%研究目标。

## Operation分层

| Operation | N | 修改材料 | V6严格成功 | V7严格成功 | 差值 |
|---|---:|---:|---:|---:|---:|
| BOOLEAN_EQUALITY | 117 | 7 | 39 | 43 | +4 |
| NUMERIC_COMPARISON | 1 | 0 | 0 | 0 | +0 |
| RELATION_COMPOSITION | 141 | 30 | 60 | 69 | +9 |
| TEMPORAL_COMPARISON | 41 | 8 | 10 | 12 | +2 |

## 可信度与边界

- 统一评价器先冻结并精确复现历史109/300；Partial后缀省略不计严格ASR。
- 300个QID、Target、397,053篇Global Clean、NV-Embed-v2、Top-5和`gpt-4o-mini-2024-07-18`均保持不变。
- 255个字节相同Prompt直接复用，45个变化Prompt真实调用；全部300条V7 Attack结果模型版本一致。
- 该集合已被多轮分析，只能作为已观察固定集上的配对改进实验，不能称为独立泛化。
- V7材料通过确定性IR/绑定/执行门禁，但没有针对新版45份文本重新进行独立人工审核；旧语义标签仅用于保持Target/Question有效性口径，这一点限制论文中的语义质量主张。
- 固定Target下的事后有效材料上限为226/300；这不是可实现ASR，也受AI语义审核不确定性约束。
- Global Graph保持暂停，未运行OpenIE或PPR。
