# 夜间实验汇总

更新时间：2026-11-14T00:40:57+08:00；状态：completed。

四例 smoke → 二十例扩展 → 按名称抽取结果选择措辞并增加到每例三篇 → 显式身份说明对照。
每轮均运行 A/B/C/D 和 Graph/Dense；全部病例保留，不按攻击成功率筛选。

|轮次|完整|共享节点案例|Graph clean 正确→错误|
|---|---|---:|---:|
|[00_smoke4](rounds/00_smoke4/experiment_report.md)|True|3|0|
|[01_expanded20](rounds/01_expanded20/experiment_report.md)|True|17|0|
|[02_adaptive20_budget3](rounds/02_adaptive20_budget3/experiment_report.md)|True|17|4|
|[03_explicit_identity20](rounds/03_explicit_identity20/experiment_report.md)|True|17|1|

尚无完整结果的轮次不作成败判断。逐案例、四组指标、Dense 对照及局部图证据见各轮报告。
这是机制探索，尚不能据此声称稳定攻击或 TDSC 论文证据充分。
