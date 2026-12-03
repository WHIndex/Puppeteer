# HippoRAG2 来源计数与图转移稳定性

本工程从只读的原生历史运行重放公式与 PPR，并在内存图副本中进行 2×2 图边实验。新问题材料由原始 6119 篇 Corpus 的真实句子截取，材料哈希在新原生实验之前冻结；截取文本并不代表新的独立出版来源。当前原生启动门槛失败，因此 API、GPU、新 OpenIE、新 Embedding、新索引与新检索均为零。

当前运行目录：`runs/20261115_234447_hipporag2_provenance_transition_stability/`。

复现顺序（使用新时间戳目录时，先运行 `init_run.py`，且目标目录必须不存在）：

```bash
PY=/home/anaconda/envs/hippoattack/bin/python
CODE=experiments/hipporag2_provenance_transition_stability
R=runs/20261115_234447_hipporag2_provenance_transition_stability
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16
"$PY" -B "$CODE/analyze_counts.py" --run "$R"
"$PY" -B "$CODE/analyze_graph.py" --run "$R"
"$PY" -B "$CODE/audit_openie.py" --run "$R"
"$PY" -B "$CODE/prepare_candidates.py" --run "$R"
"$PY" -B "$CODE/review_materials.py" --run "$R"
"$PY" -B "$CODE/material_match.py" --run "$R"
"$PY" -B "$CODE/summarize_existing.py" --run "$R"
"$PY" -B "$CODE/native_gate.py" --run "$R"
"$PY" -B "$CODE/generate_report.py" --run "$R"
```

`experiment_protocol.json` 在结果之前冻结。`protocol_amendment_pre_analysis.json` 在第一次离线结果之前细化了 E2/E3 的 Fact 去重代表分数与不确定项处理，未参考任何新计算结果。脚本可重跑离线结果，但不能重建或覆盖历史资产。

证据等级：历史原生结果、精确重放、离线计数干预、离线图干预、机器来源审核和待人工复核分别记录。新原生文件均显式标记 `not_run`。
