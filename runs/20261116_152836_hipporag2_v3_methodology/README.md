# HippoRAG2 V3 离线方法学审计

运行 `run.py`，只读取已保存的 V2/历史资产，生成独立时间戳运行目录。外部 API、OpenIE、Embedding、Reader、知识更新与原生索引调用均为 0。

```bash
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_v3_methodology/run.py
```

`qualification.py` 定义五层候选资格和验证函数。标签是事后文本初筛，不是独立人工事实审核；Gold 信息仅供研究者分层、来源重叠和结果评价。新的 V3 选材或原生实验必须另行冻结和执行。

本运行的原始输入只读。`validation.json` 仅表示离线交付已核验，`v3_readiness_gate.json` 明确表示原生实验尚未就绪。
