# 双种子与图传播正负例离线分析

本目录的 `analyze.py` 仅读取已完成运行的 CSV、JSON、JSONL 和报告，不调用 API，不重建索引或 PPR。它把 33 个原生更新条件与两项历史 Discovery 分开统计。所有因子反事实均来自历史保存的运行。

运行：

```bash
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_mechanism_positive_negative_analysis/analyze.py --run runs/<新时间戳>_hipporag2_mechanism_positive_negative_analysis
```

输出目录必须不存在，以免覆盖历史结果。`input_manifest.json` 保存输入哈希；`validation.json` 检查合并行数、反事实数、源哈希和零 API 约束。`unified_mechanism_dataset.csv` 中 `historical_discovery=1` 的两行不进入 33 条件统计。空白数值表示现有 Trace 无法识别，不能当作零。
