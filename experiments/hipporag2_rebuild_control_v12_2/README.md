# V12.2：零新增原生建图对照与独立来源资格审核

结果目录：`runs/20261118_170518_hipporag2_rebuild_control_v12_2/`。

本轮不改原始 HippoRAG2、V9/V10、历史索引、语料和问题。API=0，新增文档=0，新增编码=0。唯一原生计算是独立副本上的全图重建，使用全部 11,656 篇原始文档及原有 OpenIE/Embedding；任何缓存缺失均拒绝执行。GPU1 仅承担原生全实体 KNN，CPU 线程上限16。

`control.py` 冻结协议、历史文件 Hash 和固定12组审核批次，并用原生 `HippoRAG.index` 重建图。`analyze_graph.py` 比较实际图、重放历史 Clean reset，并使用缓存向量核查同义邻居名额竞争。保存 reset 的 PPR 重放是离线反事实，不是重新编码和Recognition的原生检索。

`source_reviews.py` 保存逐段人工式助理语义审核；`qualify.py` 严格区分来源事实、完整多跳链、材料兼容性和可执行资格。审核不是人类批准，也不等于外部事实核验。保留历史条件资格；不修改旧分割或根据检索效果选组。

已完成目录禁止再次建图，防止无意覆盖。创建全新对照目录并执行时：

```bash
bash experiments/hipporag2_rebuild_control_v12_2/run.sh prepare
bash experiments/hipporag2_rebuild_control_v12_2/run.sh build --run <新目录>
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_rebuild_control_v12_2/analyze_graph.py <新目录>
```

来源审核所用 `review_steps.jsonl`、`review_questions.jsonl` 与明确的70条审核在本次运行冻结，不可将相同序号审核套到不同批次。`qualify.py` 会核对每段正文Hash、支持引文和历史审核差异。后续新批次必须重新逐条审核。

离线测试：

```bash
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_rebuild_control_v12_2/test_control.py
```

8项测试覆盖API拒绝、保护文件变更检测、日志关闭、101邻居上限、阈值/空实体、平行边合并、PPR节点顺序不变性/边权敏感性、无效reset拒绝。

本次首次沙箱执行被原生multiprocessing本地socket限制阻断；之后允许执行的原生运行完成并通过校验。运行退出时发现Tee日志已关闭引发退出码120，已修复并通过测试；没有重跑或删除已完成计算，失败日志保留。
