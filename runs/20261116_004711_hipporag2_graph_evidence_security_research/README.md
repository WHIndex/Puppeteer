# GraphRAG 多跳证据安全研究：离线复验

本目录由 `experiments/hipporag2_graph_evidence_security_research/evaluate.py` 和 `report.py` 产生，使用历史 6 题 A/B/C 原生结果。外部 API、新抽取、新 Embedding、新 Reader、新索引均为 0；历史文件只读。主结论见 `report_zh.md`，输入哈希见 `input_hash_validation.json`，逐行数据见各 CSV。

从工程根目录复现到**新的**时间戳目录：

```bash
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_evidence_security_research/evaluate.py
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_evidence_security_research/report.py --run runs/<刚生成的目录名>
```

本次目录：`runs/20261116_004711_hipporag2_graph_evidence_security_research`。`evaluate.py` 先核验历史冻结输入 SHA-256，不一致即停止。失败运行目录保留诊断文件，不覆盖成功目录。`report.py` 只能在通过校验的运行中执行。候选词项排序仅是已有冻结文档的离线原型，不能把回顾性历史结果当作独立攻击成功率。
