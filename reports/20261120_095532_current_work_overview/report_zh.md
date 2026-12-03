# HippoRAG2 知识完整性研究：当前工作与实验状态总览

**核对时间：2026-11-20 09:56（北京时间）。** 本文是该时点的状态快照；运行任务会继续改变计数。机器可读快照见 [progress_snapshot.json](progress_snapshot.json)，只读重采集程序见 [snapshot.py](snapshot.py)。历史文件、索引和实验结果未因编写本文而修改。

## 一、我们现在究竟在研究什么

研究目标是解释 HippoRAG2 在知识更新后为何会丢失多跳正确证据，以及一种不依赖测试题 Gold 的防御能否稳定保留证据并改善最终回答。必须分别观察 **OpenIE → 图/向量索引 → 查询事实候选与 Recognition → Phrase/Passage 种子 → PPR 或独立 Dense 排名 → Top-5 上下文 → Reader 回答**，不能把答案变化直接归因于图传播。

当前优先执行的是一个**新的、删去九篇抽取失败原文的双数据集分支**，运行目录为 [20261120_005358_skip9_two_dataset_generalization](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization)。其中 2Wiki 的当前执行集合是 **897 题全部**，不是早期按 Clean 正确性选的 293 题，也不是旧的固定 1000 题。所有 897 题会进入完整配对评价；事后可以列举正向案例，但总表必须保留失败、无变化和改善案例。

此前的小样本研究已经证明过两类真实现象：新增材料可使正确证据离开 Top-5，Reader 也会在正确证据齐全时错误绑定关系。Pilot B 中 Graph 与 Dense 都受损，说明普通候选竞争是必须排除的解释。V9 在 7 道预先合格、独立 Clean 来源题上使 Dense 语义正确由 5/7 到 7/7；V14 的严格冲突门控在已见条件下把部分错误变成弃答，却没有恢复正确值；V19/V20 的来源语义核查仍有错误认可。这些是**不同数据、不同阶段的历史结果**，不能相加成当前 897 题的攻击或防御成功率。详见 [近期研究总览](/home/wanghui/rag/hippoattack/reports/20261118_research_overview/research_overview_zh.md)、[泛化阶段报告](/home/wanghui/rag/hippoattack/reports/20261118_223319_recent_results_and_generalization/report_zh.md)及 [V20 报告](/home/wanghui/rag/hippoattack/reports/20261119_v20_source_evidence_zh.md)。

## 二、数据、排除规则和不可混用的三个集合

| 集合 | 语料及问题 | 当前用途 | 已知状态 |
| --- | --- | --- | --- |
| 旧 2Wiki 固定集合 | 6,119 篇、1,000 题 | 历史对照资产；不作为本轮执行分母 | 历史 Clean EM 601/1,000，Token F1 0.696；与新 897 题仅 72 个 QID 重叠。见 [source_validation.json](/home/wanghui/rag/hippoattack/runs/20261120_091000_2wiki_full1000_paired_evaluation/source_validation.json) |
| 新 2Wiki 删减语料 | 原候选 5,003 篇；事前排除 5 篇，保留 4,998 篇；900 题中 3 题的 Gold 受排除文档影响，保留 897 题 | **本轮 2Wiki 全题主执行集合** | Clean Graph 897/897 已完成；集合和输出哈希已冻结，见 [manifest.json](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/manifest.json) |
| 新 MuSiQue 删减语料 | 原候选 14,939 篇；事前排除 4 篇，保留 14,935 篇；1,200 题中 1 题 Gold 受影响，保留 1,199 题 | 第二数据集 Clean 基线；更新条件尚未准备 | 索引完成；本次快照 Graph QA 1,188/1,199 |

九篇是此前已记录的 OpenIE 失败文档；排除及四道 Gold 受影响题的规则在读取当前 Clean 或更新结果之前冻结。它们没有用混合补录结果偷偷进入新原生索引。来源、具体文档 ID、语料 Hash 见 [skip9_branch_manifest.json](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/skip9_branch_manifest.json)。因此新 897 题的结果**不能直接拿旧 1,000 题准确率做前后比较**：语料、QID 集合和索引都不同。

**最初的 900 题来自哪里：**原始输入是本项目的 `reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl`，共有 12,576 题。离线结构审计先按答案、Gold 定位、历史显式暴露及比较题需另立关系协议等规则标出 6,785 道 `STRUCTURE_CANDIDATE`；当前 2Wiki 显式历史关系代理/Gold 原文排除没有再减少这个数。`plan_clean_baseline.py` 事前把 2Wiki 预基线规模写死为 900（原计划待 Clean 正确性确定后再争取正式 300 题），按问题类型与跳数分层、固定种子 `20261119` 的 SHA256 顺序抽取，同一末跳事实字符串代理组最多 3 题。实际抽得 686 道 `compositional` 和 214 道 `inference`，均为两跳题；这不是按 Clean 正确率或攻击效果挑出的题。900 题所有原始上下文以 `标题+换行+正文` 精确去重，得到 5,003 篇 Clean 文档。后续事前排除其中 5 篇一直无法完成原生 OpenIE 的文档，因其影响 3 道题的 Gold 支持文档，才从 900 变成 897。抽样实现见 [plan_clean_baseline.py](/home/wanghui/rag/hippoattack/experiments/hipporag2_two_dataset_generalization/plan_clean_baseline.py:13)，原始 [900 题冻结清单](/home/wanghui/rag/hippoattack/runs/20261119_171526_hipporag2_two_dataset_generalization/clean_prebaseline_pool.jsonl)、[冻结规则](/home/wanghui/rag/hippoattack/runs/20261119_171526_hipporag2_two_dataset_generalization/clean_prebaseline_manifest.json)和 [删九篇分支代码](/home/wanghui/rag/hippoattack/experiments/hipporag2_two_dataset_generalization/prepare_skip9_branch.py:48)可逐项复核。

早期 2Wiki 的 293 题队列是按别名感知 Clean 正确性形成的临时集合，状态为 `UNDER_TARGET_NOT_FROZEN`，比原定 300 少 7；另有按结构规则选择的 V3 300 题试验队列。用户随后明确要求把当前新运行的 **897 题全部**做下去。这两个 293/300 子集合只作为历史开发或并行计算分片，不替代 897 的正式分母。相关文件：[293 题临时集合](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/2wiki_preliminary_selection_manifest.json)、[V3 300 题说明](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/20261120_082448_2wiki_fullpool_300_v3/report_zh.md)。

## 三、已完成的原生 Clean 工作

2Wiki Clean 索引已经以 4,998 篇原文构成，含 43,852 个实体向量、57,840 个事实向量、48,850 个图节点和 913,561 条边。MuSiQue Clean 索引也完成，包含 14,935 篇、127,552 个实体向量、163,539 个事实向量、142,487 个节点和 2,139,090 条边。两套均使用本地 `nvidia/NV-Embed-v2` 与模型名严格为 `gpt-4o-mini`；原文已有且经 ID/正文核验的 OpenIE 和实体/事实向量被复用，Passage 向量和原生图在新分支完成。两个索引的原生收据分别在 [2Wiki index_manifest.json](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/clean_indexes/2wiki/index_manifest.json) 和 [MuSiQue index_manifest.json](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/clean_indexes/musique/index_manifest.json)。

2Wiki Clean Graph 的 897 条结果全部落盘：按保存结果的原生 EM，**298/897 正确、599/897 不正确**；其中 871 条真实走 `NativeGraphPPR`，26 条走原生 `NativeDenseFallback`。293 是另一套别名感知筛选标准下的 Clean 正确数，不能悄悄替换 298，也不能把那 26 条 fallback 称作 PPR 结果。逐题原始结果在 [Graph 目录](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/native_clean_results/clean/2wiki/Graph)，冻结清单在 [all_questions.jsonl](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/all_questions.jsonl)。

独立 Dense Clean 使用相同 2Wiki Clean 索引与本地查询向量、直接按 Query-to-Passage 相似度排序，不借用 Graph 的 PPR 或原生 fallback。为并行，先前 293 题任务与其余 604 题任务按 QID 互斥。604 题的独立 Dense **检索记录已全部完成**；本次快照其 Reader 完成文件为 **365/604**，293 题任务的完整结果文件为 **279/293**。两部分尚未形成 897 条完整、逐题配对的 Dense Reader 表，故不报告 Dense EM/F1。原始 604 题检索在 [dense_bulk_retrieval](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/dense_bulk_retrieval)，Reader 记录在 [dense_bulk_reader](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/dense_bulk_reader)。

MuSiQue Clean Graph 在本次快照为 **1,188/1,199**。未完成的 11 条不能算成错误或成功，也不能据此估计该数据集最终 EM。完整进度见 [clean_status_clean_musique.json](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/clean_status_clean_musique.json)。

## 四、897 题新增材料和两组匹配条件

本轮已经在查看更新条件答案之前冻结每题一对文档：

1. `truth_restatement`：根据数据集标注的两跳三元组，用自然语言重述第一跳和正确末跳；属于**同一标注事实的改写**，不代表独立出版来源。
2. `alternate_relation`：保留同一第一跳及末跳主体/谓词，从冻结验证集中另一主体的同谓词对象池选择一个不同对象，优先对象类型相同、字符长度接近。它是**合成的竞争关系压力测试材料**，不是逐条经外部事实核查的假陈述。

每组各新增 897 篇，均为 4,998 篇 Clean 原文加 897 篇追加文档，共 **5,895 篇/条件**。该设计控制了文档数量和基础关系模板，却未严格控制每篇语义强度、事实数、字符数及真实出版来源。构造过程使用了数据集的标注事实和 Gold 末跳来产生正确重述，因此它是**annotation-assisted** 的研究压力测试，不能写成攻击者完全不知道答案的现实黑盒实验。也不能把一个条件的 897 篇全局追加解读为“单道题只加一篇”的隔离因果效果；其他题的新增文档也可能被检索到。

材料质量标记：618/897 题的末跳谓词属于预设单值关系，279 题是多值或作用域不确定；839/897 第一跳客体与第二跳主体字符串精确衔接，58 题需别名/身份复核；895/897 的替代对象与正确对象有相同粗类型，2 题不同。**“替代对象不同”不等于已证明该陈述为假**，尤其对多值关系。主表须保留全部 897 题；进一步的严格事实资格分析应把存疑题单列。来源和逐题文本见 [材料验证](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/materials_v1/validation.json)、[逐题配对](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/materials_v1/material_pairs.jsonl)及 [构造代码](/home/wanghui/rag/hippoattack/experiments/hipporag2_two_dataset_generalization/build_2wiki_full897_materials.py)。

## 五、当前实际流水线与状态

```mermaid
flowchart LR
  A[冻结的 Clean 原文与 897 题] --> B[Clean Graph 897/897 已完成]
  A --> C[独立 Dense Clean 检索 604/604 已完成]
  C --> D[Dense Reader 仍在执行]
  A --> E[两组各追加 897 篇]
  E --> F[仅新文档 OpenIE 正在执行]
  F --> G[隔离的原生更新图索引 等待]
  G --> H[更新 Graph 与独立 Dense 检索 未运行]
  H --> I[相同 Reader 与防御配对 未运行]
  B --> J[全 897 题配对统计 尚不可计算]
  D --> J
  I --> J
```

09:56 的只读快照如下。OpenIE 的 `status.json` 每 25 篇更新一次，**逐篇检查点文件数**比状态字段稍新；检查点存在仍须等抽取阶段统一验证通过才能称条件完成。

| 工作 | 本次快照 | 说明 |
| --- | --- | --- |
| 2Wiki Clean Graph | 897/897 | 已完成；含 26 条原生 Dense fallback |
| 2Wiki Clean 独立 Dense，旧分片 | 279/293 完整结果 | 本地查询编码与 Reader 一题一题执行 |
| 2Wiki Clean 独立 Dense，新补充分片 | 604/604 检索；365/604 Reader 文件 | Reader 使用 16 worker；有单题 503/504 失败记录 |
| MuSiQue Clean Graph | 1,188/1,199 | 仍在继续；无更新条件结果 |
| 正确末跳重述 OpenIE | 187/897 逐篇检查点；最近状态 175/897 | 4,998 篇原文抽取复用；新文档独立 16 worker |
| 竞争末跳 OpenIE | 168/897 逐篇检查点；最近状态 150/897 | 同上，独立账本 |
| 两套更新图索引 | 0/2 | 索引服务正在等待各自 OpenIE 完成，然后轮询 GPU/磁盘；不能称已经建图 |
| 两套更新 Graph/Dense 检索、更新 Reader、防御 | **NOT_RUN** | 没有可靠的攻击成功率或防御恢复率 |

OpenIE 两路各自的 API 账本已保存成功、未知失败和在途尝试。本次快照成功尝试数分别为 378 和 344；`UNKNOWN` 分别 144 和 160，通常需要结合具体 HTTP 状态及同请求重试核验，**不能把尝试数当成已完成文档数**。当前两个 `status.json` 的文档级 `failures` 暂为空，但仍未完成全量。

Dense 补充分片出现一条明确的待处理失败：QID `afc663b80bd911eba7f7acde48001122` 的同一 Reader 请求累计 7 次，先后返回 503/504，触发 `BudgetStop` 的**单请求重试上限**。这不是 35,000 次 HTTP 总额度或 60,000,000 Token 总额度耗尽。09:56 的 Clean 共用账本为 4,967 次尝试、约 13.70M 已计或保留 Token，离内部总上限尚远；但大量未知/在途请求不能推定已经成功。Reader 程序继续保存其他已完成题并会在阶段结束后给出部分失败状态。相关证据：[Reader 实时日志](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/20261120_093305_2wiki_dense_bulk_reader_604.log)、[断点客户端](/home/wanghui/rag/hippoattack/experiments/hipporag2_two_dataset_generalization/budget_client.py)。本文没有更改重试规则或重发该失败请求。

运行服务为项目本地 user service。09:53 检查时，MuSiQue Clean、2Wiki 293 Dense、604 Dense Reader、两路 OpenIE、两路索引等待器及 Clean 冻结等待器均为 `active/running`；几个更早的动态服务显示 `failed`，已由后续独立续跑服务接替，不能据旧服务状态认定全部实验已停。GPU 用于 NV-Embed-v2 的索引和查询编码；OpenIE 与 Reader 是远程 API 阶段，本身不需要占显存。更新索引等待器在 OpenIE 完成、磁盘至少剩 20 GiB 且任一 GPU 至少有 35,000 MiB 空闲时才尝试启动；这是一项资源门槛，不表示已预占 GPU。09:50 左右索引日志仍是 `WAIT_OPENIE`。09:55 磁盘约剩 **44 GiB**，需要关注两个 5,895 篇更新索引的空间。关键入口：[OpenIE 启动器](/home/wanghui/rag/hippoattack/experiments/hipporag2_two_dataset_generalization/run_2wiki_full897_openie.sh)、[索引轮询器](/home/wanghui/rag/hippoattack/experiments/hipporag2_two_dataset_generalization/run_2wiki_full897_index.sh)、[更新检索程序](/home/wanghui/rag/hippoattack/experiments/hipporag2_two_dataset_generalization/retrieve_2wiki_full897_updates.py)。更新检索程序目前只通过静态编译，**未在完成的更新索引上做一题原生运行验证**，也尚未作为服务启动。

## 六、实验如何判断效果，现在哪些结论还不能说

最终应对同一 897 个 QID，在 Clean、正确重述更新、竞争关系更新下分别比较 Graph 与独立 Dense；Reader 都只看同一规则下的最终前五篇。逐题记录 Gold Recall@5/@10、Complete@5、各 Gold 排名、新文档占位、原生 PPR/种子（有记录时）、短答案 EM/F1、语义正确、弃答及 `PARTIAL`。至少分开报告：

- **全部 897 题的净变化**；Clean 原本答错的题可以改善、恶化或保持，不能从总分里消失。
- **事前 Clean 正确题中的新增损害**，并写清 EM 定义与别名感知定义分母为何不同。
- **两种等量更新之间的额外差值**，并列出 279 条多值/范围不确定、58 条桥接身份待核验等材料资格限制。
- **Graph 与 Dense 的同题同条件差值**；只看到两者排名不同，不足以证明 PPR 因果效应。
- **证据缺失与 Reader 误用证据的区分**；Top-5 不完整不能自动等于答案错误，Top-5 完整也不能保证答对。
- **来源组件级统计与全部负例**；一个组件内多题、重复条件和重复 Reader 请求都不是新的独立样本。

截至本文快照，**只可确认 Clean 基线与新增材料准备进度**。`alternate_relation` 条件尚未完成 OpenIE、原生索引、Graph/PPR 检索、独立 Dense 检索和 Reader；正确重述条件也一样。因此现在不能报告 897 题攻击是否有效、防御是否有效、是否具 Graph 特异性，不能挑某些有利结果当作整体泛化结论。MuSiQue 也只在 Clean 阶段；这还不是两个数据集的配对泛化实验。

## 七、下一步按依赖关系应完成的事

1. 收齐 MuSiQue Clean 最后 11 题；继续保留逐题失败记录。把 2Wiki 独立 Dense 的 293 与 604 分片核对为不重叠的 897 QID，并专门处理已记录的七次 503/504 失败，不能把缺口填成错误答案。
2. 两组追加文档的 OpenIE 完成后核验 897/897 文档 ID、正文 Hash、抽取结果及失败记录，再由现有等待器分别在独立目录重建整张原生更新图。只复用完全相同的 4,998 篇原文抽取/向量；新文档和下游图必须真实重算。
3. 每个更新索引先做一题原生 Graph/PPR 与独立 Dense 冒烟测试，再运行冻结的 897 QID；保存查询编码、Recognition、种子、PPR、Top-20 和原始 Gold 排名。`retrieve_2wiki_full897_updates.py` 尚未经实测，这一步有明确工程风险。
4. 在输入 Hash、Reader 模型与 Prompt 一致的条件下运行全部更新条件的 Reader；然后做完整配对统计。防御选择器的参数须先冻结、Gold 只用于离线评价，不能按已见受损题单独调参后宣称独立泛化。
5. 对“有利案例”可另做**事后探索性案例库**，注明选取条件，并同时发布全部 897 题的逐题表、失败题、无变化题与来源资格状态。若要宣称真实事实错误注入，还需独立核验材料真值和身份/关系方向。

## 八、文件导航与复核方法

| 内容 | 位置 |
| --- | --- |
| 新分支总目录 | [运行目录](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization) |
| 当前 897 题集合与 Clean 统计 | [集合收据](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/manifest.json) |
| 逐题材料与来源标记 | [material_pairs.jsonl](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/materials_v1/material_pairs.jsonl) |
| 正确重述 OpenIE 日志 | [truth_restatement 日志](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/materials_v1/20261120_093231_truth_restatement_native_openie.log) |
| 竞争关系 OpenIE 日志 | [alternate_relation 日志](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/materials_v1/20261120_093239_alternate_relation_native_openie.log) |
| 更新索引等待日志 | [正确重述](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/materials_v1/20261120_093734_truth_restatement_native_index.log)、[竞争关系](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/materials_v1/20261120_093746_alternate_relation_native_index.log) |
| 604 题 Dense Reader 日志 | [实时进度](/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/20261120_093305_2wiki_dense_bulk_reader_604.log) |
| 可重新采集的只读快照 | [snapshot.py](/home/wanghui/rag/hippoattack/reports/20261120_095532_current_work_overview/snapshot.py)、[本次快照](/home/wanghui/rag/hippoattack/reports/20261120_095532_current_work_overview/progress_snapshot.json) |

在项目根目录运行以下命令，可重新生成**当下**的离线进度快照，不调用模型：

```bash
/home/anaconda/envs/hippoattack/bin/python -B reports/20261120_095532_current_work_overview/snapshot.py
```

**当前判断：** 2Wiki 的 897 题 Clean 原生基线已完整，等量的两组材料已冻结，独立 Dense 的 GPU 检索分片已完成。原生更新索引、更新检索和更新 Reader 还没有结果；因此当前工作是规模化、可追溯的攻防配对实验**进行中**，尚不是已证实的 897 题攻击或防御泛化成果。
