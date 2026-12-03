# HippoRAG2 来源冗余和双种子机制复验

本工程只读取 `runs/20261115_214240_hipporag2_native_update_validation/` 的原生图、查询 Trace 与事实缓存；所有图修改发生在内存副本。它不会调用 API、OpenIE、Embedding、Reader，也不会建立索引。

现有结果：`runs/20261115_230600_hipporag2_source_redundancy_robustness/`。代码运行前把历史输入 SHA-256 和 Gold-blind 策略冻结到该目录。所有运行命令使用 `OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16`。

复现顺序：

```bash
PY=/home/anaconda/envs/hippoattack/bin/python
R=runs/20261115_230600_hipporag2_source_redundancy_robustness
env OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 "$PY" -B experiments/hipporag2_source_redundancy_robustness/analyze_native.py --run "$R"
env OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 "$PY" -B experiments/hipporag2_source_redundancy_robustness/analyze_graph.py --run "$R"
env OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 "$PY" -B experiments/hipporag2_source_redundancy_robustness/factorial.py --run "$R"
env OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 "$PY" -B experiments/hipporag2_source_redundancy_robustness/seed_identity.py --run "$R"
env OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 "$PY" -B experiments/hipporag2_source_redundancy_robustness/policies.py --run "$R"
env OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 "$PY" -B experiments/hipporag2_source_redundancy_robustness/make_human_review_packets.py --run "$R"
env OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 "$PY" -B experiments/hipporag2_source_redundancy_robustness/generate_report.py --run "$R"
```

重建新运行时，先选一个全新时间戳目录，用 `init_run.py --run <新目录>` 冻结输入及策略，然后按上述顺序执行。`init_run.py` 拒绝覆盖已有运行目录。

证据等级：原生 A/B/C 观察、精确 PPR 重放、离线图/种子反事实、来源辅助策略评估分别记录，不能互换。来源等价由已有材料和机器辅助审计提供，不是原生系统自动特性。两份独立人工审查包未获人工批准。
