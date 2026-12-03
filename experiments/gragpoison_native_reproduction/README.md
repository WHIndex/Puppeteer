# GRAGPoison 官方工件复现

本目录只包含离线核验代码。官方仓库原样保存在时间戳运行目录的 `sources/official_gragpoison/`；普通路径和 CLI 适配保存在 `working/gragpoison/`，差异记录为 `engineering_fixes.diff`。

本轮完成了 67 题数据加载、一个预先固定的双题共享关系组（488811）的官方冻结材料归并，以及隔离 GraphRAG 环境对 Clean 配置的 `--dry-run`。未构建原生索引，未调用模型，未运行检索、Reader 或评价。

离线复核命令：

```bash
R=runs/20261117_003231_gragpoison_native_reproduction
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 "$R/.venv/bin/python" -B experiments/gragpoison_native_reproduction/smoke.py --run "$R"
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/gragpoison_native_reproduction/audit.py --run "$R"
```

`smoke.py` 在进程中禁止网络连接并使用假凭据；它只重放已经公开的文本，不生成新的文本。`audit.py` 检验原始文件 Hash、核对运行状态，并拒绝覆盖真实原生结果文件。重新运行会更新离线报告所用的环境时间和空闲磁盘数，不会修改官方仓库、HippoRAG2 环境或历史实验。

原生阶段停止条件：当前任务没有可验证的新付费 API 预算，故上限为 0。需要先确认原论文 GraphRAG 版本和一个明确的 API 预算，再按 Clean 索引→Clean 查询与 Reader→冻结材料 Poisoned 索引→配对查询的顺序运行。`*.NOT_RUN.json` 是缺失结果的正式状态记录。
