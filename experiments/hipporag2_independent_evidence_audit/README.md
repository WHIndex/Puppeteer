# HippoRAG2 独立证据复核

本目录只读取冻结的 Corpus、原生 Trace、索引图及历史 Reader 输出，重建 Karel、q4、q1 三例的完整证据。不会调用 API、Embedding、OpenIE 或 Reader，也不会重建索引。

运行：

```bash
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_independent_evidence_audit/audit.py --run runs/$(date +%Y%m%d_%H%M%S)_hipporag2_independent_evidence_audit
```

程序在新运行目录保存输入 Hash、逐篇全文、事实矩阵、图实体审计、历史 Reader 映射、两套独立匿名审核包及报告。`human_review_status.json` 始终是 `pending_human_review`，程序不会代替真人签署。`blind_mapping_custodian.json` 是解盲文件，不应交给审核员。
