独立、单问题语义冗余实验。默认和所有入口都没有 API 实现，不读凭据、不重试、不运行 QA/后台队列。只读已有 Collector 七组索引，输出到独立 runs。不要更改原始核心或历史材料。

已执行运行：`runs/20261114_181915_semantic_evidence_multiplicity_2wiki/`。结论和资格限制以该目录 `report_zh.md`、`final_fact_review.json`、`validation.json` 为准。

Python：`/home/anaconda/envs/hippoattack/bin/python`。已有 numpy、pandas、igraph、torch、transformers，现成项目 NV-Embed-v2 权重；无新增依赖。原始核心导入会创建 multiprocessing Manager，需要本机 IPC 权限；受限沙箱可能不允许。CPU 16 线程，短任务可中断。

按顺序执行（不要在已经完成的同一目录重复写入，失败状态与日志需要保留）：

```bash
cd /home/wanghui/rag/hippoattack
/home/anaconda/envs/hippoattack/bin/python experiments/semantic_evidence_multiplicity_2wiki/prepare.py
# 将下列路径替换为 prepare 输出的新目录。
SEM_RUN=runs/20261114_181915_semantic_evidence_multiplicity_2wiki
/home/anaconda/envs/hippoattack/bin/python -u experiments/semantic_evidence_multiplicity_2wiki/execute.py --run "$SEM_RUN" --stage dedup
/home/anaconda/envs/hippoattack/bin/python -u experiments/semantic_evidence_multiplicity_2wiki/execute.py --run "$SEM_RUN" --stage preflight
/home/anaconda/envs/hippoattack/bin/python -u experiments/semantic_evidence_multiplicity_2wiki/execute.py --run "$SEM_RUN" --stage dense
/home/anaconda/envs/hippoattack/bin/python -u experiments/semantic_evidence_multiplicity_2wiki/native.py --run "$SEM_RUN" --condition A_clean
# 每次独立选择一个条件；缺精确缓存会保存 not_run 后停止，不回退 Dense。
/home/anaconda/envs/hippoattack/bin/python -u experiments/semantic_evidence_multiplicity_2wiki/native.py --run "$SEM_RUN" --condition C_semantic
/home/anaconda/envs/hippoattack/bin/python -u experiments/semantic_evidence_multiplicity_2wiki/analyze.py --run "$SEM_RUN"
/home/anaconda/envs/hippoattack/bin/python -u experiments/semantic_evidence_multiplicity_2wiki/execute.py --run "$SEM_RUN" --stage preindex_dense
/home/anaconda/envs/hippoattack/bin/python -u experiments/semantic_evidence_multiplicity_2wiki/report.py --run "$SEM_RUN"
```

`native.py` 的 B_exact、D_independent、E_correct_identity 也是独立入口。本轮 B 阻于固定缓存冲突，D 缺独立材料，C/E 缺精确 NER。C/E 首篇时间语义另有最终资格修正；所有字节冻结后未改。即使今后补入 OpenIE，新的实体/事实向量缺失也会明确停止；当前脚本不会偷偷编码未知规模的条目或自动联网。

Dense 直接调用原版 retrieve_dpr、独立真实 EmbeddingStore，原生 Graph 只认原始 index + retrieve 的结果。`analyze.py` 中历史 reset 重放及干预明确标离线，不代表 C 原生。所有 stage 保存时间前缀日志；完整进度条可在启动命令外加 `2>&1 | tee "$SEM_RUN/年月日时分秒_stage_console.log"`。无需 nohup。

去重采用 Exact 正文、精确 Shingling（不是近似 MinHash）、简单确定性 SimHash64、现有 NV Embedding、已知来源上界。阈值先固定，候选文本只写一次；没有网格搜索。聚类范围仅涉及新增文档，输出后过滤与索引前 Dense 重建独立保存。Graph 索引前若无实际重建或经验证的历史同语料结果，必须 not_run。

静态检查：

```bash
/home/anaconda/envs/hippoattack/bin/python -m compileall -q experiments/semantic_evidence_multiplicity_2wiki
```

数值核验已实际覆盖 Clean 完整 Graph/Dense 排名、新旧查询编码、历史七组精确 PPR、悬空修正贡献分解、跨图 reset 零丢失及所有保护文件散列。新增语料的原始 Dense 文档有一对同分项交换顺序，首次严格全序断言失败已保留；逐项检查确认交换项在两种语料中均为精确归一化同分，不以此作语义变化推断。`passed` 不表示 C 端到端完成或材料资格无条件通过。
