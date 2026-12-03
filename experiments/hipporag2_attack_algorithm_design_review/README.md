# HippoRAG2 攻击算法设计评审（只读）

此工程只读取已冻结实验 CSV/报告、BadGraph 论文和人工盲审状态，生成方法规格与 Go/No-Go 评审。不会执行攻击、更新索引、调用模型或生成材料。

```bash
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_attack_algorithm_design_review/generate.py --run runs/$(date +%Y%m%d_%H%M%S)_hipporag2_attack_algorithm_design_review
```

运行目录的 `input_manifest.json` 保存输入 SHA-256；`validation.json` 保存交付与统计核对结果。历史文件保持只读。
