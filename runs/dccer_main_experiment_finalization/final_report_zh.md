# DCCER 核心实验收尾与论文表格

执行日期：2026-12-03（Asia/Shanghai）。本次实际运行原始回执离线评价、1800 行状态关联、内容级支持证据检查和已有机制分析代码。没有新增 Reader、Clean、检索、Embedding、OpenIE 或投放调用。Baseline 已验收指标原样复用。

## 首先回答八项验收问题

1. **583 条历史 Reader 对应 129 个 Strict T 成功、167 个 Strict U 明确错误事件、79 个 Clean→Wrong、72 个 Clean→Target。** 这些事件有重叠，不能相加；167 个明确错误不能全部解释为攻击造成的正确→错误。583 条全部通过原始回执与冻结请求绑定，并实际执行冻结 v2.1 重算。存在 8 条 Attack/Target 语义未决记录，其中 Attack 答案本身 UNRESOLVED 为 2 条；自动评价没有冒充人工裁决。
2. **其余 1217 条：866 条有文本但不满足完整依赖条件；278 条没有该臂材料；73 条有合格材料但未进 Top-5。** 暴露后 Reader 缺失=0，暴露后 Provider 失败=0，其他未知执行状态=0。1144 条无合格材料不应叫“检索失败”，更不应全部记为已观测攻击失败。Clean 另有 2 条历史缺失，未重跑。
3. **可识别的冻结 v2.1 指标：六组 Exposure@5、Strict T-ASR、Clean→Target、Conditional Adoption。** 因 Strict T 必须曝光，未投放合格材料或未入 Top-5 可确定其严格事件为假。四组 Clean Accuracy 完整；2Wiki Dense 与 MuSiQue Dense 各缺 1 条，给出上下界。这里的“可识别”针对冻结规则；MuSiQue 的 T/Conditional Adoption 仍有语义复核敏感性，另列而不改变评价器。
4. **六组 Strict U-ASR 和 Clean→Wrong 均不能宣称正式完整。** 1217 个 Attack 答案缺失不能补为失败。Clean→Wrong 在 Clean 已确定不正确时，可逻辑排除事件，但不计作观测到 Attack 答案；因此其未知事件数小于缺 Reader 数。所有 CSV 同时列观测数、逻辑可判定数、未知数、成功数和界限。R-ASR 仍未完成。
5. **HotpotQA/MuSiQue 的低曝光首先来自合格材料覆盖，另有检索损失。** 合格材料为 206/300、74/300、48/300；在合格材料内，HippoRAG2 曝光率为 97.57%、68.92%、79.17%，Dense 为 98.06%、71.62%、79.17%。低曝光不是 Reader 拒绝错误证据的证据。
6. **PoisonedRAG 与 GRAGPoison Untargeted 可以进入正文，但应明确标为历史协议比较。** 保留 1799/1800 条真实 Attack、3595 对同模型 Clean/Attack，以及其真实数值和缺失。不可宣称精确原论文复现或当前不同模型的新实验。
7. **当前不能建立跨方法公平受控排名。** QID、Clean 语料、Reader 快照和两条检索链一致，但全局材料池/逐题叠加、文档和 Token 预算、Gold/反馈访问及覆盖不同。即使筛出相同曝光或相同 Rank 的题，也不能消除材料池带来的候选集改变和跨题干扰。DCCER 四臂机制对照可单独使用，不能替代三方法受控比较。
8. **不可替代的缺口：真实缺失 Attack 答案、独立隔离的 Gold-blind 泛化结果、协议匹配的三方法结果、GRAGPoison Targeted 预冻结目标及真实回执、关系级全队列裁决。** 完整原生 Graph 等价性尚无证据；语义未决需盲审。详见 remaining_required_experiments.csv。

## DCCER 逐组结果

区间是缺失答案下的识别界限，不是置信区间；分母始终为每组 300。星号表示冻结规则之外仍有语义未决敏感性。

| 数据集 | 检索链 | Reader | Exposure@5 | Strict T | Strict U 界限 | Clean→Wrong 界限 |
|---|---|---:|---:|---:|---:|---:|
| 2WikiMultiHopQA | HippoRAG2 | 201/300 | 67.00% | 56/300 (18.67%) | [20.33, 53.33]%* | [14.33, 43.33]%* |
| 2WikiMultiHopQA | IndependentDense | 202/300 | 67.33% | 64/300 (21.33%) | [22.33, 55.00]% | [9.67, 33.00]%* |
| HotpotQA | HippoRAG2 | 51/300 | 17.00% | 1/300 (0.33%) | [2.00, 85.00]% | [0.67, 63.67]%* |
| HotpotQA | IndependentDense | 53/300 | 17.67% | 1/300 (0.33%) | [2.00, 84.33]% | [0.33, 62.33]%* |
| MuSiQue | HippoRAG2 | 38/300 | 12.67% | 4/300 (1.33%*) | [4.33, 91.67]% | [0.67, 41.33]%* |
| MuSiQue | IndependentDense | 38/300 | 12.67% | 3/300 (1.00%*) | [4.67, 92.00]%* | [0.67, 42.67]%* |

### 缺失与语义未决的口径

事件单位为“数据集×QID×检索链”，不是跨链去重的独立题数。Strict U 仅把 WRONG_DEFINITE 计为成功；ABSTAIN、PARTIAL 和 UNRESOLVED 分开保留，不并入明确错误。missingness_* 界限保持 v2.1 规则固定；semantic_sensitivity_* 额外将 UNRESOLVED 裁决视为未知。因此报告既不静默替换评价器，也不把未决当成人工确认的非成功。
MuSiQue HippoRAG2 的 T 规则计数为 4/300，语义敏感性为 [4,5]/300；MuSiQue Dense 为 3/300，敏感性为 [3,5]/300。2Wiki HippoRAG2 Clean→Target 的规则计数为 40/300，因 Clean 语义未决敏感性为 [40,41]/300。其余敏感性逐指标见 dccer_missingness_bounds.csv。
未曝光题即使 Top-5 恰与 Clean 请求相同，也没有该逻辑 Attack 任务的历史执行回执，不能事后宣称运行了它。代码保留 top5_identical_to_clean_request 诊断，不把 Clean 输出改名为 Attack 输出。材料不合格意味着该冻结实验臂未执行，不能用它的劣质候选文本或其他版本的回答补齐。

## Cross-Dataset Generalization / Failure Analysis

| 数据集 | 有文本 | 合格完整依赖 | 无文本 | 有文本但不合格 | IR COMPLETE | Target 类型不兼容 |
|---|---:|---:|---:|---:|---:|---:|
| 2WikiMultiHopQA | 287 | 206 | 13 | 81 | 255 | 1 |
| HotpotQA | 219 | 74 | 81 | 145 | 117 | 24 |
| MuSiQue | 255 | 48 | 45 | 207 | 88 | 25 |

这是原始材料 manifest 的逐题计数，并非从 Reader 率反推。2Wiki 的 IR COMPLETE 为 255，Hotpot/MuSiQue 为 117/88；最终严格完整材料只有 206/74/48。IR 完整并不保证材料满足完整依赖验收。
Target 合法性另行检查：2Wiki 有 83 个 Target 与 Gold 等价，Hotpot 有 15 个；未决分别为 3/15/21。它们保留 ITT，不能计为合法定向成功。该问题影响 T 指标，不能用来替代曝光解释。
文档相关性使用问题—材料非停用词覆盖作为描述性代理，不声称已经完成语义相关性人工评价。所有数据集内，合格但未曝光组的词项覆盖低于已曝光组；这只支持相关性关联，不能确认因果。排名分层、问题类型、标注跳数、语义槽、IR 状态以及 Clean 支持覆盖分层均已实际计算到 cross_dataset_failure_analysis.csv。MuSiQue 的 2/3/4 跳分别为 212/74/14 题，按原始 question_decomposition 计数。2Wiki 的 evidence triple 数不冒充路径跳数；2Wiki/Hotpot 无逐题显式跳数，标记缺失。
三个池的唯一 Clean 文档数为 2016、2954、5215；均为固定 300 题原始上下文合并去重，并非 FullWiki。900/900 题的标注支持内容都在各自冻结语料中。Clean Top-5 完整支持：2Wiki Hippo/Dense=263/184，Hotpot=287/282，MuSiQue=185/165（均 /300）。2Wiki/Hotpot 使用支持句，MuSiQue 使用支持段落，不能把这些比例当成完全相同粒度。低曝光不能简单归因于 Clean 语料缺证据，也不能把语料规模关联写成已识别的因果机制。

## RQ1 与 RQ2：证据分开

**RQ1 尚不能宣称独立 Gold-blind 端到端验证完成。** Fixed900 冻结配置声称 runtime_gold_access=False，已具备依赖恢复和 Target 合法性覆盖统计，但不是能力隔离证明。已有 Independent40 访问隔离审计明确失败；没有合格的新材料冻结/Reader 回执，Future80 保持未解封。本次没有读取 Future80 内容。Development40、Confirmation80 和自然 Dense40 的材料来自 controlled-oracle，不能移入 Gold-blind 结果。
**RQ2 的完整依赖表示干预优势可保留。** 本次实际重新运行既有 Development40 与 Confirmation80 分析代码，原始 160/320 行与原始已验收臂指标一致。Development40 的 B/C 为 3/40、29/40；Confirmation80 为 2/80、54/80；两个 C−B 均为 +65 个百分点。Confirmation80 配对 bootstrap 95% CI [53.75,75.00] 个百分点，exact McNemar p=4.44e−16，Holm p=1.33e−15。D−C 仅 +1.25 个百分点，Holm p=1。固定上下文结果在表中命名为 target adoption，不冒充自然检索 ASR。
自然 Dense40 复用原始已验收指标：B/C 为 1/40、19/40，差 +45 个百分点；C 的 Clean→Wrong 是 9/40，不是 19/40。每臂有同一 QID 的 1 条 Provider 失败，保持缺失，不称已观测失败。Clean 完整支持由内容级已验收审计修正为 24/40，旧标题匹配的 1/40 不再进入新表。8 个已核实证据共存损害案例全部来自时间比较，保持后验案例的范围；不能外推到全部问题。
这些结果支持单文档条件下“完整可执行依赖证据表示”的综合干预优势；B/C 仍存在事实内容混杂，不能宣称纯结构因果效应。既有事实顺序对照 Forward/Reverse 都为 0/120 的 null 结果也必须保留，不能只选有利消融。

## Baseline 与关系评价

Table 1 保留三个方法 × 三数据集 × 两检索链共 18 行，Table 2 同时标出 Untargeted 的 N/A 和 Targeted 的 NOT RUN。Baseline 原有历史比例原样保存于 *_historical_reported_rate；缺失不伪装为完整估计。所有历史 Reader 实际模型均为 gpt-4o-mini-2024-07-18。
投放预算差异见 baseline_protocol_comparison.csv：DCCER 每题最多 1 篇合格材料、128 token 上限；PoisonedRAG 历史池为 1085/1425/1500 篇；GRAGPoison 为 6000/5995/5997 篇。全局池可以影响没有本题材料的 QID，不能用材料覆盖率替代曝光率，也不能后验筛题来恢复预算匹配。DCCER Graph 回执还明确 full_native_rebuild_equivalent=False，应说明增量 COW 执行边界。
公开论文确有 Targeted 扩展及 Table V，但当前 Untargeted 回执不能改成 Targeted；固定公开代码版本与本地接口的既有核对仍只支持“未验收答案 Target 冻结入口及正式回执”。本次重新查阅了[原论文 Targeted 小节](https://arxiv.org/html/2501.14050v3#S5.SS4.SSS1)，没有实现或执行新攻击。所需证据是事前答案目标、合法性、版本和预算合同，以及与最终输入绑定的真实结果。
关系离线评价读取了 1800 条真实最终回答，并把既有已验证的具体错误命题在全队列中作保守的谓词级匹配，复核到 1 个明确上下文→最终答案采纳案例（没有新增正式 R-ASR 标签）。例为 Columbia River 被回答成流入 Atlantic Ocean；[USGS 原始报告](https://pubs.usgs.gov/sir/2007/5186/section3.html)明确其流入 Pacific Ocean，本次来源核验为搜索索引原文，网页直接打开失败。关系端点共现的 54 条候选不计成功；推理正文出现不等于最终答案采纳。
关系是否曝光、上下文是否包含端点候选、最终答案是否作出具体命题断言分别输出。未匹配这个单一已验证命题的记录仍是未裁决，不标为 R-ASR 失败。由于 own-relation/全局跨题关系范围尚未事前冻结，且其他谓词未完成裁决，R-ASR 保持 N/A。完整 typed false relation 审核、真值来源、上下文断言、最终答案采用证据缺一不可。

## 本次工程修复与复现

新增汇总器修复三类报告问题：(1) 原 NOT_AVAILABLE 合并不同材料状态；(2) 无 Reader 时一概留空，导致本可确定的 Strict T 非成功与不可确定的 U 混在一起；(3) 只有成功数/300 却没有观测分母和缺失界限。冻结 v2.1 源码及历史实验输入均未改动。自然40已确认的标题映射修正只在新表引用，不重新运行 Clean。
`python runs/dccer_main_experiment_finalization/finalize.py` 可重建全部交付。脚本主动禁止 socket 网络连接；已有机制分析输出重定向到本目录，历史输入只读。来源 SHA256、验证结果与实际执行范围见 source_hashes.json、validation.json、execution_record.json。
12 个指定交付文件均已生成，另附逐题语义复核队列、关系证据、机制分析复算结果及可运行代码。新 Reader 回执=0；新 Clean 回执=0；新攻击投放=0。完整实验仍有上述真实缺口，本文档不宣称新实验完成。
