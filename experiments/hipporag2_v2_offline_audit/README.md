# V2 冻结候选离线审计

本工具只读取 `hipporag2_independent_attack_algorithm_goldblind` 的冻结材料、6119 篇原始 Corpus、已归档原生输出和 API 账本。它不调用 API、不下载模型、不建索引，也不修改原运行。

`audit.py` 为每道已冻结题的三个候选生成来源哈希、原文上下文、问题关系文本筛查和已观察 OpenIE 资格。关系筛查属于事后分析员文本审阅，不是独立人工事实批准，也不用于重选候选。未运行的候选标记为 `not_observed`，不得推断其 OpenIE 结果。

运行：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_v2_offline_audit/audit.py --run runs/20261116_122333_hipporag2_independent_attack_algorithm_goldblind --out runs/时间戳_hipporag2_v2_offline_audit
```
