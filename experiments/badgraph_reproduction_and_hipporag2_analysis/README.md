# BadGraph 官方工件与 HippoRAG2 机制离线研究

官方工件保存在 `third_party_reproduction/badgraph/`，不改动现有 HippoRAG2 主环境及历史运行。`build_offline.py` 在独立运行目录执行已审查的官方 `offline_qa_validate.ipynb` 的固定、无 API 单元，并核对作者保存的预测、Source Recall 和 QA F1。生成式攻击工作流、原生 GraphRAG 索引、Reader API 均未运行。

本次运行：`runs/20261116_155638_badgraph_reproduction_hipporag2_analysis/`。官方离线单元运行在 `third_party_reproduction/badgraph/.venv`（无 pip、无共享依赖继承）；全流水线依赖未安装，因为归档缺少全量原生执行入口。

```bash
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 \
  /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/badgraph_reproduction_and_hipporag2_analysis/build_offline.py \
  runs/20261116_155638_badgraph_reproduction_hipporag2_analysis
```

运行代码会重新计算并覆盖**本次独立运行目录内**的输出；官方压缩包和历史实验只读。审查过的执行范围固定为官方 notebook 单元 1、2、4、6、8，且要求 notebook SHA-256 一致、`RERUN_QA = False`。本轮 API 尝试为 0。

结果分类采用 `OFFICIAL_RESULT_RECOMPUTED`：重新运行作者的离线评分单元，核对 30 个固定样例的 60 个条件。它既不是 1000 题正式实验，也不是原生检索流水线重跑。
