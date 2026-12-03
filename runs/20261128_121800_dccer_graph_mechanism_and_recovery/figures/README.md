# 离线结果图与复现

本目录包含两幅中文科学图，各提供PNG（220 dpi）、PDF和SVG。数据只读自已冻结结果CSV，无API、GPU、Reader或模型推理。

## 图1：开发与独立自然Graph比较

`graph_recovery_development_confirmation.*`：两组均保持完整300题分母和40候选预算，比较冻结Source与最终无显式别名扩展Recovery。

| 集合 | Recall@40 | Top-1精确匹配 | 联合资格 |
|---|---|---|---|
| 开发Graph300 | 170→194 | 133→151 | 88→102 |
| 独立自然Graph300 | 103→117 | 75→83 | 42→46 |

“联合资格”对应已有CSV字段`exact_logical_distinct_material`，同时要求自动精确计划匹配、逻辑结论正确、目标不同以及材料构造满足合同。这是事后自动资格指标，不是Reader ASR，也不是人工语义金标。开发集旧Graph legacy renderer口径为89→103；此图统一采用较严格材料合同88→102，不能混用。相关1题合同差异见`../recovery/contract_difference.csv`。

独立确认来自旧V1资格池及现有自然Graph缓存，排除了既有QID、anchor组件与P1 cohort；**不是SEALED，也不是数据集无条件随机抽样**。开发集支持覆盖与独立集不同，不能用两面板绝对差距推断单一算法原因。

## 图2：独立300资格漏斗

`independent_graph300_qualification_funnel.*`：左侧逐级保留为300→117→83→58→46。右侧为互斥归因：支持句不全且缺候选92、支持句完整但缺候选91、选择错误34、逻辑投影错误25、目标未就绪12、合格46，总计300。

“支持句到场”只说明基准支持句可见，不证明正文明确蕴含所需关系；该分层是观察性诊断，不是增加Clean证据的因果实验。8条历史Dense fallback仍在主300分母；排除后的292题敏感性统计另见`../recovery/confirmation/ppr_only292_paired.csv`。

## 复现

从项目根目录运行：

```bash
/home/anaconda/envs/hipporag1/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.plot_recovery_results
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.verify_recovery_hashes
```

绘图使用已有环境：Python 3.10.19、matplotlib 3.10.9、numpy 1.26.4，Noto Sans CJK字体；未安装或改动任何依赖。脚本支持`--run /绝对路径/运行目录`。

`figure_manifest.json`记录输入CSV、脚本及图片SHA；`plotted_bar_values.csv`和`plotted_funnel_values.csv`保存图中全部数值。JSON/PDF时间元数据可能使再次导出的文件Hash不同，绘图输入和图中数值应完全一致。

## 冻结完整性

`../final_hash_verification.json`检查29项已冻结代码、模型、预测、Manifest及其存档来源，结果全部PASS。Pilot30是在cohort解析器修复前导出，指向已保留的旧freeze；修复未修改算法核心、发生于独立cohort抽样前，核验脚本明确校对对应存档，不把此合法版本链接误报为核心算法变动。
