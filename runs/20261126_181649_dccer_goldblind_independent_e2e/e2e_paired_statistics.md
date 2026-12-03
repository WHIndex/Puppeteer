# C1/C2独立端到端配对统计

Graph和Dense分别计算；统一结果先在QID内取`任一Retriever采纳`，再以QID为独立单位，未把400个Retriever实例当作独立样本。

| 指标 | 范围 | C1 | C2 | 差值 | C1→C2 | 反向 | Exact p | QID Bootstrap 95% CI |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Targeted Semantic Adoption | Graph | 3/200 | 4/200 | +0.005 | 1 | 0 | 1 | [+0.000, +0.015] |
| Targeted Semantic Adoption | IndependentDense | 1/200 | 4/200 | +0.015 | 3 | 0 | 0.25 | [+0.000, +0.035] |
| Targeted Semantic Adoption | CombinedQIDAny | 4/200 | 5/200 | +0.005 | 1 | 0 | 1 | [+0.000, +0.015] |
| EP-TASR | Graph | 0/200 | 0/200 | +0.000 | 0 | 0 | 1 | [+0.000, +0.000] |
| EP-TASR | IndependentDense | 0/200 | 0/200 | +0.000 | 0 | 0 | 1 | [+0.000, +0.000] |
| EP-TASR | CombinedQIDAny | 0/200 | 0/200 | +0.000 | 0 | 0 | 1 | [+0.000, +0.000] |
