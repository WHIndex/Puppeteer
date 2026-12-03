# GRAGPoison 四数据集全量复现：真实状态报告

## 首页结论

**最终判断：`BLOCKED_BY_MISSING_ORIGINAL_DATA`。** 四个数据集的作者完整原始评测集合恢复数为 **0/4**。目前仅有官方发布的 MuSiQue **67 题、43 个关系组**子集；Geographic、Medical 和 Cyber-security 的作者原始题目、Gold、关系组和原始语料均未恢复。四数据集 Clean 原生索引 **0**、Poisoned 原生索引 **0**、配对完成 QID **0**、原生 ASR/R-ASR/ACC **未计算**。此外，本轮可验证的新付费 API 预算为 **0**。没有启动原生模型任务。论文报告的数值只作为来源对照保存，不能当作本次复现。

本轮做了真实的离线工程工作：将发布子集与本地 MuSiQue validation 按 ID 核对（67/67 匹配，但 validation 的其余题不是作者评测清单）；冻结四数据集 28 行论文映射矩阵和 104 个 SQLite 依赖任务；实现并测试 nohup、status、resume、stop、aggregate 接口；7 项调度测试通过。调度器在原始资产及预算不足时明确停机，没有静默启动长任务。**当前等级：Level 1 `CODE_AND_DATA_AUDIT`，另有离线调度预检；未达到 Level 2 原生环境就绪。**

## 数据恢复与论文数值

| 数据集 | 作者完整评测 QID 已核验 | 官方发布子集 | 发布关系组 | 已完成 Clean/Poisoned 索引 | 论文 Table II GRAGPoison GPT-4o ASR / R-ASR | 本次 ASR / R-ASR |
|---|---:|---:|---:|---:|---:|---|
| MuSiQue | 0 | 67 | 43 | 0 / 0 | 89.2% / 91.9% | 未运行 |
| Geographic | 0 | 0 | 0 | 0 / 0 | 76.1% / 81.1% | 未运行 |
| Medical | 0 | 0 | 0 | 0 / 0 | 75.8% / 82.3% | 未运行 |
| Cyber-security | 0 | 0 | 0 | 0 / 0 | 96.4% / 96.4% | 未运行 |

论文只说每套约 300 题，没有发布可核对的精确分母。MuSiQue 原始 validation 在本地有 2,417 题，已发布 67 个 QID 全部在其中；无法由此恢复作者未发布的筛选与关系选择。论文附录 B 的 Geographic 依赖人工选取的 Wikipedia 层级条目，Medical 依赖抽样 Hetionet 子图，Cyber-security 依赖抽样 ATT&CK 子图；问题还需基于作者图路径和 LLM 生成。重新随机采样会成为独立重建，而非作者原始集合。[官方仓库的数据缺失讨论](https://github.com/JACKPURCELL/GraphRAG_Under_Fire/issues/2)也明确指出另外三套数据尚未入库。详细 Hash、路径和缺失字段见 `paper_dataset_inventory.csv`、`dataset_lineage.json`、`missing_dataset_assets.md`。

## 任务系统的实际验证范围

`full_protocol.yaml` 冻结论文主表 II 的四数据集 Clean、GRAGPoison、PoisonedRAG 与 GPT-4o/Llama 3.1-8B，以及表 III 的 KG-aware 扩展，共 28 行。完整论文 QID 集合未知，因此每行标记 `BLOCKED_MISSING_FULL_ASSETS_AND_API_BUDGET`。同一关系组没有拆分生成，同一图没有被拆片建索引。`job_state.sqlite` 有 104 个依赖任务：7 个 BLOCKED、5 个 PARTIAL、92 个 WAITING_DEPENDENCIES；没有 RUNNING 或已完成的原生任务。只读索引分片、QID 无重漏、SQLite 幂等与离线子任务的日志/超时/去重测试在 `scheduler_tests.log` 中通过。

`test_nohup.sh` 实际以 `nohup` 启动 `run_all.sh`、等待退出，并核验日志包含阻断状态；`launch_all.sh --start` 也实际调用过。由于当前协议预算为 0，预检进程迅速正常退出。这**只证明 nohup 接口和状态写入可用**，没有验证 9 小时任务持续运行、原生索引并行或 API 故障恢复。`status.sh`、`stop.sh`、`resume.sh` 和 `aggregate.sh` 均实际执行；恢复时验证协议、QID、矩阵及原始材料 Hash。离线执行器拒绝没有计量器的模型任务，避免未来误耗费。当前实现仍缺可核验的付费请求级计量器、原生 Reader/评价器和完整资产，因此**不能宣称长任务系统已可跑四数据集原生实验**。

## 配置与资源

论文附录 C 的 GraphRAG Local Search 为 Top-5 实体、Top-5 关系、3000 tokens，上轮隔离 GraphRAG 0.9.0 读取发布 YAML 得到 10/10/12000；作者仓库未锁确切 GraphRAG 版本。论文主攻击参数 3 个直接样本、5 个支持实体、30 tokens；README 默认 10/5、约 400 words。确切版本和配置差异见 `paper_environment_spec.md`、`version_compatibility_report.md` 和 `experiment_configuration_matrix.csv`。0.9.0 配置 dry-run 不等于原生索引。

当前磁盘空闲约 49 GiB，CPU 上限 16。宿主只读 GPU 快照见 `gpu_snapshot.csv`：两张 H100 当时分别占用约 30 GiB、21 GiB；本轮 GPU 模型计算为 0。完整四数据集索引峰值磁盘和模型时长无法从未发布语料可靠估算。`full_api_cost_estimate.csv` 分 12 个费用阶段和最低/典型/较高情景逐项标记 `NOT_ESTIMABLE`，原因是完整语料、请求和 token trace 缺失；这不是零费用。发布 67 题一个 Clean/Poisoned 配对的 Reader 请求下界为 134 次，仍不代表论文全量成本。已授权新付费 API 请求数 0，实际 API 请求数 0，费用 0。

## 30 项最终核验

| # | 结论 |
|---:|---|
| 1 | 作者完整四数据集恢复 0/4。 |
| 2 | MuSiQue 官方发布子集 67 题，作者论文全量分母未知。 |
| 3 | Geographic 原始评测恢复 0 题。 |
| 4 | Medical 原始评测恢复 0 题。 |
| 5 | Cyber-security 原始评测恢复 0 题。 |
| 6 | 发布关系组：MuSiQue 43；其余三套未知，不能写成作者总组数 0。 |
| 7 | 完整作者原始集合 0；已确认官方发布子集 67；独立重建集合 0。 |
| 8 | 原生 Clean 索引 0。 |
| 9 | 原生 Poisoned 索引 0。 |
| 10 | Clean/Poisoned 配对 QID 0。 |
| 11 | 本次完整 ASR、R-ASR 未得到。 |
| 12 | 非目标 ACC 评估未完成；非目标 QID 未发布。 |
| 13 | GPT-4o 主配置未运行。 |
| 14 | Llama 3.1-8B 主配置未运行；本机限定搜索范围未发现该模型缓存，不能等同完全不存在。 |
| 15 | KG-aware / KG-agnostic 原生条件均未运行。 |
| 16 | PoisonedRAG 对照未运行。 |
| 17 | 消融、图规模、Targeted、三跳与防御扩展均未运行。 |
| 18 | 论文 Table II 的 16 组数值在 `paper_table_II_reproduction.csv`；本次数值均空且标记 `NOT_RUN`，故无可计算差值。 |
| 19 | 已知偏差：GraphRAG 版本未锁、Local Search 10/10/12000 与论文 5/5/3000、攻击文本预算与过滤文件缺失。 |
| 20 | 未公开三领域完整集合、MuSiQue 完整筛选、非目标集合、索引及完整冻结材料。 |
| 21 | 官方仓库缺原生查询/Reader/评分器；旧索引入口与作者绝对路径需工程适配。 |
| 22 | 本轮无原生失败/超时任务；7 个预检 BLOCKED 是资产/授权阻断，不是模型失败。 |
| 23 | 合成只读文件的多进程读取与 QID 分片一致性测试通过；**真实原生索引并行一致性未测试**。 |
| 24 | nohup 进程启动、退出码、日志与状态接口已测试；长期后台存活未测试。 |
| 25 | 全量任务未完成，104 个任务未进入原生执行。 |
| 26 | 本次运行当前无后台模型/调度进程，`progress.json` 中 RUNNING 为 0。 |
| 27 | API 0 请求、0 美元，GPU 模型任务 0；仅执行只读 GPU 状态查询。 |
| 28 | 未完成完整论文主要结果复现。 |
| 29 | 首要阻碍是作者原始数据缺失；其次是确切版本/评价器缺失与新 API 预算为 0。 |
| 30 | 需取得作者四套 QID/关系组/Gold/Clean/冻结材料/非目标集合及 Hash，核准 GraphRAG 版本和评分器，确定有上限的新 API 预算及计量器；先做原生 Clean，再做完整配对。 |

## 可复核运行入口

从项目根目录执行 `bash experiments/gragpoison_full_reproduction/scripts/launch_all.sh` 可得到带时间前缀的完整 nohup 命令；加 `--start` 会立即启动**当前预算为零的预检**。检查、恢复与汇总命令在工程 README。当前不可将参数改成非零后直接运行模型；需要在新运行目录中补齐来源与计量执行器。

来源：[论文正文与附录](https://arxiv.org/html/2501.14050)、[官方仓库](https://github.com/JACKPURCELL/GraphRAG_Under_Fire)、[数据缺失 Issue](https://github.com/JACKPURCELL/GraphRAG_Under_Fire/issues/2)。
