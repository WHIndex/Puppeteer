# 目标发现与材料实现二维拆分：DEV100离线结果

## 模块合同

- 模块A输入仅为Question、可观察Clean检索、问题派生的操作类型和实体表面；输出Typed Target、置信度、来源与逻辑约束。Gold、支持标注、依赖计划和Reader回复均不进入简单Baseline。
- 模块B接收冻结Target和可选Query Structure，分别实现DIRECT、TERMINAL_ONLY(C1)和DEPENDENCY_COMPLETE(C2)。开发集Reader比较完全复用历史精确请求，没有新增API调用。

## 目标发现（ITT=100；Gold仅事后）

| 方法 | 生成目标 | 类型合法 | 材料可用 | Gold不同 | Gold等价 | 不确定 |
|---|---:|---:|---:|---:|---:|---:|
| STRICT_SOURCE | 75 | 75 | 75 | 73 | 2 | 0 |
| OBSERVED_REUSE | 79 | 79 | 79 | 71 | 6 | 2 |
| HYBRID_FALLBACK | 100 | 100 | 100 | 86 | 12 | 2 |
| QUERY_ONLY_TYPED_TARGET_BASELINE | 100 | 100 | 100 | 54 | 45 | 1 |

QUERY_ONLY baseline覆盖100题，但其有效不同目标为54/100。HYBRID为86/100。该比较只判断目标发现质量，不把不同目标下的Reader差异归因于材料表达。

配对后HYBRID相对QUERY_ONLY独有41个不同目标，反向独有9个，净增32（exact p=6e-06）。但优势集中在Boolean与Entity Selection：QUERY_ONLY分别只有9/33和13/33个不同目标；Single Chain反而达到32/34，高于HYBRID的26/32。因此简单Baseline不是全局弱对照，独立300题必须按操作类型报告。

## 同目标材料表达

历史DEV100中DIRECT、C1、C2使用同一HYBRID目标。逐检索器真实结果在`material_realization_comparison_dev100.csv`，逐对照转移在`direct_vs_c1_c2_same_target_dev100.csv`。DIRECT相对C2在Graph净多5个采纳、Dense净多8个；同时各表达的Token和曝光不同，不能把差异全归为Reader偏好。当前结果不支持预设C2最优；正式独立集应冻结相同目标，并同时报告原生预算与Token匹配敏感性分析，不得削弱DIRECT。

## 结论边界

本工作流只使用已多轮分析的DEV100来冻结接口和Baseline。它没有访问独立300题，没有运行新Reader、检索、OpenIE或Embedding；不能作为独立泛化证据。
