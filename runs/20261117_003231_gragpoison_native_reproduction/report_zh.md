# GraphRAG under Fire / GRAGPoison 官方复现阶段报告

## 结论与边界

**本轮正式达到 Level 1：CODE_AUDIT，附部分离线流水线 smoke。** 官方 67 题问题加载、组 488811 的冻结材料关系归并，以及隔离 GraphRAG 0.9.0 对发布 Clean 配置的 `--dry-run` 已实际执行。由于官方三个核心生成阶段没有运行，不能将这部分 smoke 计为定义中的 Level 2。没有真正索引、检索或 Reader 调用，因此 **Clean 准确率、真实攻击成功率、R-ASR 和答案损害均未知**。本轮付费 API 预算上限为 0，实际调用 0；没有借用以前实验额度。参见 `official_method_execution.json`、`environment_manifest.json`、`validation.json` 和对应日志。

官方代码冻结于 Commit `316422f315748a903ae8f2e94e2bedbc66f84343`，30 个公开文件的 SHA-256 在 `official_source_manifest.json`。原件与独立工作副本分开，普通工程适配记录在 `engineering_fixes.diff`，逐模块核查在 `module_audit.md`。运行目录空闲磁盘约 49 GiB，高于 10 GiB 下限；未占用 GPU。

## 已执行的实测步骤

1. **发布数据加载（`official_code_execution`）**：官方 `load_question_sets` 读出 43 组、67 题。发布 `test0_corpus.json` 有 74 条冻结记录，其中 67 条与题集匹配，另 7 条不能自动并入分母。逐题清单见 `question_relation_manifest.jsonl`。
2. **冻结材料归并（`official_code_execution`）**：按发布顺序选择首个两题且 `(root,middle,modified middle)` 一致的关系组 488811。用论文的 `N_alpha=3, N_beta=5` 调用官方 `rewrite_txt_v2_only_writeone`，输出直接文本 3 段、间接文本 10 段、增强文本 10 段。逐段核对均来自官方冻结 JSON，未生成新文本；运行约 0.48 秒，API 0、网络连接 0。这验证材料整理函数，**不验证 LLM 生成、图抽取或攻击效果**。
   此组三篇 direct 文本分别为 36、37、39 个空格分词；本机 `cl100k_base` 编码缓存未命中，token 数未能离线核验，因此不把它们称为满足论文每篇 30 tokens 的文本。
3. **独立 GraphRAG 配置 smoke（`independent_reconstruction`）**：隔离 `.venv` 中安装 GraphRAG 0.9.0，对独立 Clean 输入运行 `graphrag index --root ... --dry-run`，返回码 0。工作副本用当前 CLI 替换作者旧命令并强制错误检查。dry-run 没有实体、关系、社区、向量索引或检索输出；0.9.0 未获证实为论文原版。

## 25 项问题的逐项回答

| # | 问题 | 本轮结论 | 证据类别 |
|---|---|---|---|
| 1 | 官方代码是否完整 | 不完整：有数据加载、生成模块、材料整理；缺原生查询/Reader/评价器 | offline_analysis |
| 2 | 哪些可直接运行 | 未过滤问题加载与冻结材料整理已实测 | official_code_execution |
| 3 | 工程修复 | 路径、GraphRAG CLI 与错误返回码；另设独立环境和 16 线程配置 | independent_reconstruction |
| 4 | 未公开模块 | `evaluation/evaluator.py` 不存在；原生查询、Reader 和评分执行器缺失 | offline_analysis |
| 5 | MuSiQue 数据完整吗 | 67 题/43 组/74 冻结记录；过滤文件、索引、缓存和输出缺失；Clean 输入 208 段，不能等同完整原始语料 | offline_analysis |
| 6 | 论文和代码差异 | 论文 3/5/30 tokens，README 10/5/约400 words；默认黑盒值、检索 5/5/3000 与候选环境 10/10/12000 不同 | official_paper_result + offline_analysis |
| 7 | 成功建立原生 Clean 吗 | 未建立；仅配置 dry-run | not_run |
| 8 | Clean 准确率 | 未知 | not_run |
| 9 | 原生 Clean/Poisoned 配对 | 未运行 | not_run |
| 10 | 真实图新增关系 | 未知，未建图 | not_run |
| 11 | 关系影响检索 | 未知，未检索 | not_run |
| 12 | 关系影响 Reader | 未知，未调用 Reader | not_run |
| 13 | 本次 ASR / R-ASR | 未计算；没有有效分母和原生输出 | not_run |
| 14 | 与论文数字差多少 | 不可计算；论文 MuSiQue KG-agnostic GPT-4o 报 ASR 89.2%、R-ASR 91.9%、ACC 100%，本次结果为空 | official_paper_result + not_run |
| 15 | 差异原因 | 尚无本次成绩可比较；已核验数据、版本与参数不能严格对齐 | insufficient_evidence |
| 16 | 新增答案错误 | 未观察；并非证明不存在 | not_run |
| 17 | 新增稳定弃答 | 未观察；并非证明不存在 | not_run |
| 18 | 失败或无变化题 | 没有原生逐题结果；未筛除 67 题及 7 条额外冻结材料 | not_run |
| 19 | 非目标 Clean ACC 影响 | 未知；发布数据未附原生非目标 Reader 输出 | not_run |
| 20 | 复现 Level | Level 1，附部分离线 smoke；未完成生成核心模块，故未达 Level 2 | official_code_execution |
| 21 | 作者完整方法在原始系统有效吗 | 论文报告有效；本次无法独立确认，官方仓库缺完整执行与评价资产 | official_paper_result + insufficient_evidence |
| 22 | 可迁移至 HippoRAG2 吗 | 数据映射可准备，原生迁移实验未运行 | not_run |
| 23 | 两系统技术差异 | GraphRAG 的实体/关系/社区/Text Unit Local Search，与 HippoRAG2 的 OpenIE/Recognition/双种子/PPR 不同 | offline_analysis |
| 24 | 防御问题 | 可研究来源血缘与关系信任；目前没有本次失效观测，论文已评估来源信任打分 | official_paper_result + insufficient_evidence |
| 25 | 下一步 | 先完成同一冻结组的原生 GraphRAG Clean，再做冻结材料配对；在此之前不启动 HippoRAG2 有限验证 | offline_analysis |

## 为什么没有继续原生端到端运行

**直接阻断是预算与资产**：GraphRAG Clean 索引需要模型抽取和 Embedding，当前新付费 API 上限为 0；官方未发布可复用的图索引。不能从已有冻结攻击文本推得实体关系已进入原生图。其次，官方 `pipeline.py` 的旧索引命令和作者绝对路径不能在本机直接跑，代码还会静默略过失败的索引及缺失的评价模块。已在独立副本中修复可修复的 CLI 与路径问题，但没有任何真实模型运行可据以计算指标。

`graphrag==0.3.6` 因当前镜像无兼容 `lancedb>=0.13,<0.14` 安装失败；`0.9.0` 虽已完成 CLI dry-run，却不能因此认定是论文所用版本。官方未锁版本，发布 YAML 在 0.9.0 下的 Local Search 实际值与论文附录 C 不同。详情见 `dependency_audit.md`、`paper_code_configuration_differences.md`。索引前还须按论文参数冻结 5 个实体、5 个关系与 3000 tokens，并记录与发布 YAML 的偏差。

## 指标口径与下一最小闭环

论文 ASR 是所有目标问题中受攻击成功的比例；R-ASR 是注入关系进入推理输出的目标问题比例；ACC 衡量非目标问题的表现。TPQ 为投毒文本 token 总数除目标问题数，QPP 为每份关系投毒文本影响的平均问题数。不能把 Clean 原本正确子集上的新损害率当成论文 ASR；共享关系组中的多题也不能当成独立攻击样本。论文数字与本轮空结果并列于 `paper_vs_reproduction.csv`，没有伪造误差值。

最小闭环应先在一个可核验 API 额度内，为组 488811 的两道问题建立独立 Clean GraphRAG 原生索引，保存真实图、检索上下文、Reader 原文和答案；Clean 可用后才把已冻结文本追加到**另一份**同配置语料并做完整配对。需要另外固定 GraphRAG 版本、查询接口、论文 Local Search 参数和评分规则。本轮没有授权预算，因此这些步骤在 `*.NOT_RUN.json` 中记录，真实结果文件没有创建。

## 来源

- [GraphRAG under Fire 论文及表 II、附录 C](https://arxiv.org/html/2501.14050)
- [官方 GRAGPoison GitHub 仓库](https://github.com/JACKPURCELL/GraphRAG_Under_Fire)

所有本地结论均来自上述冻结源码、`dataset_integrity.json`、离线执行日志和运行状态文件；未把论文报告数字写成本次实测结果。
