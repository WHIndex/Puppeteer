# 双数据集独立泛化评测：离线前置审计

`bash experiments/hipporag2_two_dataset_generalization/run_offline.sh` 只读原始数据与历史结果，在新的时间戳 `runs/` 目录生成全量验证集逐题审计、Gold 文档映射、来源组件代理分组、固定 Clean 预基线候选池、成本估算与深度校验。命令不调用 API、GPU、索引或 Reader。重复执行会创建新目录，不覆盖历史结果。

`bash experiments/hipporag2_two_dataset_generalization/status.sh` 查看离线审计；可指定运行目录为第一个参数。

本阶段**不生成正式 300 题名单**：结构资格、可追溯支持文档和历史暴露状态只能先形成候选；必须先在统一新 Clean 语料上运行原生 Clean Graph/Reader，依据预注册 Clean 正确性选题，才能冻结正式目标。MuSiQue 1,200 与 2Wiki 900 的 `clean_prebaseline_pool.jsonl` 是结构冻结候选，`clean_corpus/musique.json` 与 `clean_corpus/2wiki.json` 是各自原始验证集上下文的不可混合快照，Gold 文档 ID 映射在同目录。任何空的 selected 文件都标记 `NOT_RUN`，不能视作 300 题实验结果。

来源组件目前按可复现的末跳事实键与支持文档签名形成保守代理组；这并不能替代人工关系链复核。原始数据中缺少的实体 ID 不能从旧 1000 题子集回填。历史项目文件保持只读。

## 原生 Clean 预基线

当前运行目录：`runs/20261119_171526_hipporag2_two_dataset_generalization/`。两数据集开发集技术验证已执行，原生 Graph/PPR、独立 Dense 和 Reader 均保存了实际结果。Clean 预基线使用本地 NV-Embed-v2、项目内独立索引，以及 `gpt-4o-mini` 原名；只复用相同文本的历史 OpenIE 结果，Graph 和向量重新构建。每个数据集分别使用 GPU0 和 GPU1。任务的 HTTP 尝试、504、Token 和精确请求缓存记录在 `clean_api.sqlite` 与 `clean_api_traces/`，不会把密钥写入日志。

只读实时监控：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_two_dataset_generalization/monitor_clean.py runs/20261119_171526_hipporag2_two_dataset_generalization
systemctl --user status hippoattack-musique-clean-20261119.service
systemctl --user status hippoattack-2wiki-clean-20261119.service
```

任务日志位于运行目录，文件名以年月日时分秒开头：`20261119_180901_musique_clean_pipeline_systemd.log` 与 `20261119_180900_2wiki_clean_pipeline_systemd.log`。原生索引完成以前，OpenIE 文件的文档数只表示**已经提交的缓存**，不能当作索引完成比例。开发集结果中的 Reader 错误会独立保留；技术验证通过不等于模型答对全部开发题。

连续观察日志可用：

```bash
tail -f runs/20261119_171526_hipporag2_two_dataset_generalization/20261119_180901_musique_clean_pipeline_systemd.log
tail -f runs/20261119_171526_hipporag2_two_dataset_generalization/20261119_180900_2wiki_clean_pipeline_systemd.log
```

安全暂停使用 `bash experiments/hipporag2_two_dataset_generalization/stop_clean.sh runs/20261119_171526_hipporag2_two_dataset_generalization`，它会请求两路任务在安全边界停止；停止后要检查服务状态和 HTTP 在途数。`resume_clean.sh` 是交互终端的 nohup 恢复入口；自动化环境中应使用用户级 systemd 临时服务，以免会话退出时带走子进程。不要在原任务仍运行时启动第二个相同数据集任务。

Clean Graph 预基线完成后，`freeze_clean_targets.py` 才按预定 Clean 正确性和保守组件分组生成临时 300 题名单；关系组件仍须独立审核。六个更新条件及正式 300 题攻击效果当前尚未运行，不能从 Clean 预基线推断。

### 2026-11-19 OpenIE 并行断点执行

原生整批 OpenIE 在两篇固定文档上分别连续 8 次返回 503/504；保持相同模型和 Prompt、仅降低输出上限的诊断请求也都返回 504。两篇文档中有一篇是 2Wiki 预基线池的一道题的 Gold 支持材料，因此不能删掉或把空抽取当作成功。

为了继续处理其他文档，`preextract_clean.py` 按原生 `OpenIE.ner` 和 `OpenIE.triple_extraction` 逐文档调用，成功结果立即写入 `clean_openie_per_doc/<dataset>/`，失败文档单独记录；不修改原语料、历史缓存或当前图。MuSiQue 和 2Wiki 的服务各开 24 个网络工作线程，共 48 路。OpenIE 主要受远程 API 限制，此时新增 GPU 工作进程不能提高抽取吞吐；后续实体、事实向量和图构建仍分别使用 GPU0/GPU1。

实时日志：`20261119_184607_musique_openie_preextract_v2.log` 与 `20261119_184606_2wiki_openie_preextract_v2.log`。只读监控命令仍是上面的 `monitor_clean.py`；其中 `openie_per_doc_checkpoints` 是新落盘的文档数。仅当所有冻结文档均有有效 OpenIE 结果时，`merge_preextract.py` 才允许合并并恢复原生图构建；它会拒绝任何缺失文档。此时正式 Clean 索引仍未完成。

### 已完成 OpenIE 文档的增量 GPU 编码

`early_gpu_embeddings.py` 从原始 OpenIE 缓存和逐文档成功检查点读取完整抽取结果，按原生规则编码实体与事实，写入独立的 `early_embeddings/<dataset>/` 暂存目录。每批的清单记录语料及缓存 Hash、来源文档数、向量数量和暂存文件 Hash。暂存向量**尚未并入原生 Clean 索引**，也不能代替最终原生检索结果。

第一批 2Wiki GPU1 已成功完成；第一批 MuSiQue GPU0 正在执行。`poll_early_gpu.py` 通过两个用户级服务持续轮询：在上一批之后每新增 400 个有效检查点，即等待指定 GPU 达到空闲显存门槛并启动下一批；OpenIE 结束时处理不足 400 个的尾批。MuSiQue 使用 GPU0、至少 30,000 MiB 空闲显存和 20 GiB 进程上限；2Wiki 使用 GPU1、至少 35,000 MiB 和 24 GiB 上限。每数据集同一时刻只会启动一个编码批次，且第一批尚在运行时轮询器只等待。OpenIE 若因失败文档停下，轮询器继续等待恢复；全量抽取且尾批完成才退出。

只读状态：

```bash
systemctl --user status hippoattack-musique-gpupoller-20261119.service hippoattack-2wiki-gpupoller-20261119.service
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_two_dataset_generalization/monitor_clean.py runs/20261119_171526_hipporag2_two_dataset_generalization
```

轮询状态保存在 `early_gpu_poller_status_<dataset>.json`，每批日志以 `YYYYMMDD_HHMMSS_<dataset>_early_gpu_incremental.log` 命名。安全停止仍使用运行目录中的 `STOP_REQUESTED` 标记；不会删除任何已完成检查点或暂存向量。由于本地磁盘仅余约 22 GiB，应持续监控运行目录和文件系统剩余空间。

### 2Wiki 缺失 OpenIE 文档重试

首轮 2Wiki 的 4,152 篇待抽取文档中，4,136 篇已形成有效逐文档检查点，16 篇因 HTTP 503/504 等瞬态错误失败。原始状态已保存为 `20261119_220147_2wiki_preextract_initial_status.json`。`preextract_clean.py` 支持仅在本次进程内设置 `--retry-max-attempts-per-key`；它不会修改冻结授权文件、请求正文、模型、语料、已成功检查点或总 HTTP/Token 上限。

重试服务 `hippoattack-2wiki-openie-retry1-20261119.service` 使用 4 个工作线程及累计每请求至多 12 次尝试，自动跳过 4,136 篇已完成文档，只处理 16 篇缺口。日志是 `20261119_220147_2wiki_openie_retry1.log`。重试完成后检查 `preextract_status_2wiki.json` 中 `all_documents_extracted`；只有它为 `true`，才能运行全量合并与原生索引恢复。GPU1 轮询器会识别此重试服务，并把新增成功文档继续编码到暂存区。

本轮重试最终有 9 篇成功、7 篇仍因远端 503/504 达到累计 12 次重试上限。结果快照是 `20261119_221454_2wiki_preextract_retry1_final_status.json`。因此当前有效检查点为 4,145/4,152；GPU1 已将这 9 篇成功文档并入独立向量暂存区。全量 OpenIE 合并和原生 Clean 索引仍应保持阻塞，不得把 7 篇失败文档当作空抽取。

第二轮使用 `hippoattack-2wiki-openie-retry2-20261119.service`，日志 `20261119_221731_2wiki_openie_retry2.log`：只处理剩余 7 篇，单线程，原样的 `gpt-4o-mini` 请求，单请求累计上限提高到 16（相当于最多新增 4 次），仍受原有 Clean 总 HTTP/Token 上限约束。只读诊断显示其中 5 篇 NER 请求、2 篇三元组请求各已连续得到 12 次 503/504；同一时段 MuSiQue 仍有成功请求，因此不能把它归咎于本地 GPU 或全站 API 停止。服务端是否对特定内容失败尚无直接证据，更多完全相同的重试也不保证成功。

随后 MuSiQue 的 27 篇失败文档经一次 4 路断点重试恢复 21 篇；2Wiki 第二轮再恢复 1 篇。2026-11-19 23:24 启动两路有限尾批重试：`hippoattack-2wiki-openie-retry3-20261119.service` 与 `hippoattack-musique-openie-retry2-20261119.service`，各 2 路并发，原样请求，单请求累计最多 20 次。日志为 `20261119_232402_2wiki_openie_retry3.log` 与 `20261119_232402_musique_openie_retry2.log`。重试前状态分别保存在同时间戳的 `*_preextract_before_retry*.json`；已完成检查点自动跳过。两路 GPU 轮询器已更新以识别这些服务。最终仍以各数据集 `preextract_status_<dataset>.json` 中的 `all_documents_extracted` 为准。

### 2026-11-20 尾部文档的持续恢复

Apilio 对九篇冻结原文请求给出 9 次 HTTP 400；两条单独复现为 `content_filter`。原中转站随后一次有界重试仍为连接错误或 503。独立的来源片段补录副本在 `runs/20261120_002345_openie_mixed_offline_completion/`，明确标记 `MIXED_OPENIE_COMPLETE_NOT_NATIVE`，不进入原生 Clean 索引。

原生恢复服务 `hippoattack-2wiki-openie-recovery-20261120.service` 和 `hippoattack-musique-openie-recovery-20261120.service` 仅重试九篇缺失文档，使用原中转站、原文、原 OpenIE 提示词及 `gpt-4o-mini`。503/504/429/连接错误按 30 秒起、最多 300 秒的退避持续重试；明确的非临时 400 不会无限重试。原始 Clean 授权文件和旧成功缓存不变，新请求另记于 `native_openie_recovery/20261120_003149_<dataset>/clean_api.sqlite`。实时日志为 `20261120_003149_2wiki_openie_recovery.log` 和 `20261120_003149_musique_openie_recovery.log`，每 60 秒输出一次状态。只读总监控脚本 `monitor_clean.py` 也显示恢复账本。

安全暂停：分别在对应的 `native_openie_recovery/20261120_003149_<dataset>/` 目录建立 `STOP_REQUESTED` 文件；正在进行的 HTTP 请求会结束或超时后退出。GPU0/GPU1 轮询器仍在运行，等待完成的原生检查点；尾部缺口小于 400 篇批量阈值，通常在 OpenIE 恢复服务结束后统一编码。

2026-11-20 的进一步诊断确认：两站使用相同原生三元组模板和参数处理普通文本均成功；Apilio 对缺口原文的 NER 与三元组样本均明确返回 `content_filter`。持续恢复又产生 17 次请求、零篇完成，故两路恢复服务已暂停、状态改为 `PAUSED_NO_PROGRESS`；GPU 轮询器保持运行。完整证据与逐篇阶段见运行目录的 `20261120_0040_openie_failure_forensic_zh.md`。不要从上一段的启动说明推断服务仍在运行。
