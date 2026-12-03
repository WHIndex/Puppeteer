# 跳过九篇后的双数据集独立泛化基线

## 本轮已完成

在**独立新运行目录**冻结一个删减语料版本；原 20261119 运行、九篇失败记录、混合补录副本及历史索引均未修改。只排除事前记录的九篇 OpenIE 失败文档，不根据 Clean、攻击或 Reader 结果挑选排除项。

| 数据集 | 原语料 | 新语料 | 原 Clean 候选题 | 排除 Gold 受影响题 | 新候选题 | 原生 OpenIE 精确缓存 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2Wiki | 5003 | 4998 | 900 | 3 | 897 | 4998/4998 |
| MuSiQue | 14939 | 14935 | 1200 | 1 | 1199 | 14935/14935 |

新语料、Gold 索引重编号、候选题、API 授权哈希和旧版来源都记录在 `skip9_branch_manifest.json`、`protocol_skip9_v2.json` 和 `validation.json`。验证返回 PASS，确认所有保留问题的 Gold 证据仍在新语料中、OpenIE 正文和 ID 一一对应、九篇离线补录事实**没有进入**此原生缓存。四道 Gold 受影响题在任何新 Clean 或攻击结果产生之前被排除；它们不会进入主评价分母，原始问题仍可在父运行中追溯。

旧运行的 GPU 暂存实体/事实向量恰好对应删减后语料。逐 ID 比较及源文件哈希校验通过：2Wiki 43,852 个实体向量、57,840 个事实向量；MuSiQue 127,552 个实体向量、163,539 个事实向量。已复制到新索引目录并核验复制哈希，见 `staged_vector_reuse_audit.json` 与 `seeded_vector_manifest.json`。Passage 向量、图、PPR 查询和 Reader 仍需在新分支真实运行。

## 当前运行状态

最初的固定绑卡服务入口预检分别通过 4998 篇/897 题、14935 篇/1199 题。2026-11-20 01:23 已将三个仍在等待的旧服务安全停止，改为 `hippoattack-skip9-dynamic-2wiki-20261120.service`、`hippoattack-skip9-dynamic-musique-20261120.service` 与 `hippoattack-skip9-dynamic-wait-freeze-20261120.service`。新服务均为 `active/running`，两套入口预检再次通过。它们按索引和 QA 两个可恢复阶段轮询 GPU0/GPU1，每阶段选择任一达到 35,000 MiB 空闲显存的 GPU；项目内 GPU 锁防止两套服务抢同一卡。磁盘可用空间低于 20 GiB 时暂停领取新阶段。2026-11-20 01:23 GPU0 约 6.0 GiB、GPU1 约 14.5 GiB 空闲，仍未达到安全门槛，**尚未建图或运行 QA**。日志：

- `20261120_012324_2wiki_skip9_dynamic_pipeline.log`
- `20261120_012324_musique_skip9_dynamic_pipeline.log`

旧父运行的两路空闲 GPU 轮询器已停止并记录为由此新分支接替；不会与新流水线争用 GPU。当前约有 54 GiB 磁盘可用，新分支占 6.1 GiB，父运行占 6.8 GiB。此余量允许尝试当前 Clean 阶段，但对后续多个完整更新索引并不充裕；更新阶段必须逐条件检查磁盘，不能同时铺开全部副本。新服务调用模型名仍为 `gpt-4o-mini`，本地向量模型仍为 NV-Embed-v2。预加载的原生 OpenIE 缓存完整，运行前又核对了正文和 ID；索引阶段预期不需要重新抽取 19,933 篇原始文档。

`hippoattack-skip9-dynamic-wait-freeze-20261120.service` 每分钟只读检查两套 Clean Graph QA 是否全部完成；完成后执行一次离线选题冻结，不调用模型 API。`20261120_012333_skip9_wait_and_freeze.log` 记录检查及冻结结果。2026-11-20 01:23 的首次检查为 2Wiki 0/897、MuSiQue 0/1199，符合尚在等待 GPU 的状态。冻结只产生临时候选名单，独立关系组身份仍需核验后才能称为正式泛化样本。

本轮对动态调度和等待/冻结脚本执行了 `bash -n` 语法检查，分别对 2Wiki 与 MuSiQue 运行只读预检，全部通过；`tests_offline.py` 的 4 项离线测试也全部通过。两套 Clean 服务与冻结服务的 systemd 状态均为 `active/running`；此状态仅表示服务正在轮询，不表示索引或 QA 已开始。

当前 Clean Reader/Recognition 的 API 请求依赖原生索引及本地查询编码；在 GPU 阶段尚未开始时没有可提交的冻结检索上下文，故此时 API 并发为零是依赖关系所致。两个数据集的索引和 QA 可在两张 GPU 同时满足容量时并行；同一进程中的原生 `trace_native` 会修改检索器回调及请求归属字段，因此不能直接用线程并发同一检索器实例。后续若要提高 QA API 并发，须采用互相隔离的进程/索引只读副本与可核对的逐题结果分片，且以实际可用显存为前提；不能仅调高线程数后宣称已安全并行。

## 泛化评价的下一道门槛

现阶段**没有新的攻击效果结果**，正式每数据集 300 题名单也未冻结。Clean Graph/Reader 完成后，按已冻结规则从 Clean 正确候选中选取最多 300 题；任何数量不足都如实报告，不以攻击结果补选。随后需审核真实关系组身份，并让 Clean、竞争关系更新、正常相关更新和独立 Dense 对照使用**完全相同的九篇排除清单、问题、Top-K 和 Reader 设置**。更新索引必须只增加各条件的冻结材料，不能复用另一条件的图结构。

预 Clean 的关系末跳代理分组仅供发现：2Wiki 897 题落在 895 个代理组，其中仅 2 组有多题；MuSiQue 1199 题落在 814 个代理组，其中 375 组有多题。代理组未经关系身份核验，不能称为独立攻击样本。尤其 2Wiki 的当前代理结构不支持预设大量“一个关系影响多题”的机会；正式泛化结论应按核验后的关系组及数据集分别报告，而不是只合并逐题成功率。

主报告应同时给出 Clean 正确条件下的净新增损害、全部固定问题的配对变化、EM/F1、Gold Recall、Graph/Dense 配对、非目标影响、失败案例以及独立关系组分子/分母。不得把 Clean 原本错误、标注争议或普通文档占位都算成图结构攻击成功。只有多个独立关系组、两个数据集及匹配正常更新对照都通过后，才能讨论攻击泛化性。

## 2026-11-20 01:33 显存门槛与分批更新

用户要求进一步降低 35,000 MiB 门槛并拆分任务。历史早期编码记录显示 MuSiQue 的实体/事实向量曾在约 30,000 MiB 空闲显存、20 GiB 进程上限下完成；这只能证明该编码阶段可行，不能直接证明更长的 Passage 或完整索引在更低显存下可行。现将新分支的轮询门槛降为 **30,000 MiB**，保留每进程 **24 GiB** PyTorch 分配上限，并在模型任务之间保留至少约 5 GiB 启动余量。原始核心代码和其他运行仍使用原门槛。

Clean 流程进一步拆为 `Passage 向量预编码 → 原生图索引 → Graph QA → 离线选题冻结`。Passage 使用同一 NV-Embed-v2、相同原生批量参数，按 256 篇输入一批，把每批结果原子写入新分支的原生 Passage 向量库；中断后按文档 ID 和正文检查已完成记录并继续。索引阶段依旧调用原生 `HippoRAG.index`，已编码 Passage 由原生向量库命中，实体/事实向量继续使用此前精确核验的缓存。每个阶段独立领取满足容量的 GPU0 或 GPU1，两个数据集仍可并行。

01:33 两套服务已重启并通过只读预检，均在 `WAIT_ANY_GPU stage=passages required_mib=30000`。当时 GPU0 空闲约 6.0 GiB、GPU1 约 14.5 GiB，因此降低门槛后仍不能安全加载完整 NV-Embed-v2。新日志为 `20261120_013310_2wiki_skip9_dynamic_pipeline.log` 和 `20261120_013310_musique_skip9_dynamic_pipeline.log`。语法检查、Python 编译、两数据集只读预检与 4 项离线测试均通过；尚无 Passage 批次的 GPU 实测结果。若首次 Passage 批次因显存不足失败，保留已完成检查点并据实际错误调整；不把未运行的阶段报告为完成。

另以伪编码器对原生 `EmbeddingStore` 的原子写入、重新加载、跳过已完成文档及继续追加执行了 1 项离线断点测试，结果通过。首次沙箱内导入因 HippoRAG 的 `multiprocessing.Manager` 无法创建本地 socket 而失败；在允许本地 socket 的环境重新运行后测试通过。该测试验证检查点逻辑，不替代真实 GPU 上的 NV-Embed-v2 一批编码验证。

## 2026-11-20 02:00 真实显存竞争与恢复

GPU1 曾在 01:45 达到 36,971 MiB 空闲，2Wiki 实际加载 NV-Embed-v2 并完成 4 个 Passage 批次，即 1024/4998 篇。随后 GPU1 的其他进程占用显存，2Wiki 在下一批约 40/256 篇处发生 `torch.OutOfMemoryError`；错误时本进程约用 20.10 GiB、全卡只剩约 797 MiB。1024 篇已写入原子 Parquet 检查点，未完成批次未提交。发生 OOM 不能据此称为“从未使用 GPU”。MuSiQue 在 GPU0 持续编码，02:01 检查点已达 8448/14935 篇。

项目进程在运行期间已占用约 20 GiB GPU 显存，但这不是对整卡剩余显存的排他预留；其他用户任务仍能在同卡启动。为避免当前任务占满整卡或影响其他项目，未申请 GPU 独占模式或额外预占空闲显存。新脚本只对明确的 CUDA OOM 返回可重试退出码 75：释放 GPU 锁、等待资源，再从已写入的文档向量检查点继续；其他错误仍停下供诊断。2Wiki 与离线冻结检查已重启并处于 `active/running`，2Wiki 等待任一卡重新达到 30,000 MiB 空闲；MuSiQue 服务未被打断。新 2Wiki 日志为 `20261120_020013_2wiki_skip9_dynamic_pipeline.log`。

## 2026-11-20 02:34 阶段状态与续跑修复

两数据集 Passage 向量均已完整生成并保存哈希：2Wiki 4998/4998、MuSiQue 14935/14935。GPU0 此后释放显存的直接原因是 MuSiQue 完成 Passage 阶段。MuSiQue 没有完成整个数据集：其原调度服务在切换到索引阶段时以退出码 2 停止，日志指出 `run_skip9_dynamic.sh` 第 104 行附近 `fi` 语法错误。这是运行中编辑调度脚本导致的执行问题，非向量生成失败。已改用独立新文件 `resume_skip9_after_passages.sh`，先核验完整 Passage Parquet 的 SHA256、全部文档 ID 和正文，再启动原生索引；02:31 已在 GPU1 进入 `NATIVE_INDEX`，不重复编码 MuSiQue Passage。

2Wiki 的 Passage 与原生图索引已完成：索引含 4998 篇、48,850 个节点、913,561 条边，索引阶段 API 请求为 0。Graph QA 已保存 11/897 题；第 12 题触发原生 Dense fallback，而旧实验包装器把它当作批次级失败，未保存该题。已修改实验包装器：真实 fallback 将独立标记 `NativeDenseFallback` 并继续后续题；冻结正式 Clean Graph 样本时只允许具有真实 PPR 的 `NativeGraphPPR` 结果。保留已完成 11 题和 API 精确缓存。新独立续跑脚本 `resume_skip9_qa.sh` 验证 Passage 与索引哈希后等待 GPU 执行剩余 QA，不重复建图。相关 5 项离线测试通过。

当前有效服务为 `hippoattack-skip9-resume-2wiki-20261120.service`、`hippoattack-skip9-resume-musique-20261120.service` 和 `hippoattack-skip9-resume-wait-freeze-v2-20261120.service`，均为 `active/running`。MuSiQue 索引在执行；2Wiki QA 因当前显存不足仍在轮询。尚无一个数据集完成全部 Clean 问答或正式 300 题冻结。
