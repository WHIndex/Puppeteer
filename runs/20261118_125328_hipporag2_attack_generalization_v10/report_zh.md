# HippoRAG2 V10：关系组资格、冻结候选与独立验证可行性

生成：2026-11-18T13:23:06.397680+08:00。目录：`/home/wanghui/rag/hippoattack/runs/20261118_125328_hipporag2_attack_generalization_v10`。本轮完成离线审计、选择器实现、历史原生候选重放及测试；外部 API、索引新建、原始文档重编码均为 0。

## 结论先行

独立攻击泛化尚不能开展：28 个旧名义关系组全部能追溯到以前公开子集实验的结果暴露；严格合格 4 组，有限定可用 5 组，合计 9 组也全部已暴露。不能将这些组再命名为未见测试。新增候选不等于已有兼容研究材料。

V10 修复了目标类型和身份绑定校验，但 28 个历史上下文的最终五文档与 V9 相同，因此没有新增的答案恢复证据。此次工作没有证明 V10 比 V9 更有效，也没有完成未见攻击试验。当前决定：暂停扩大付费攻击规模，继续完成独立材料资格和算法有效性缺口。

## Phase A：真实资格与覆盖

| 资格 | 关系组 | 合格目标 QA | 来源/实体组件 |
| --- | --- | --- | --- |
| 严格 | 4 | 4 | 3 |
| 包括有条件资格 | 9 | 11 | 8 |
| 未见且材料合格 | 0 | 0 | 0 |

严格组为 36269、85713、96177、156700；有条件组为 998、37097、73615、487706、734582。734582 的冲突题 71302 保留为诊断，不进入合格分母。其余分类：{"ELIGIBLE_WITH_CAVEATS": 5, "FACT_MISMATCH": 10, "INSUFFICIENT_EVIDENCE": 5, "ELIGIBLE_STRICT": 4, "IDENTITY_AMBIGUITY": 1, "ANNOTATION_CONFLICT": 3}。原始 37 题全部保留，未修改 Gold 或材料。资格由本轮助理按本地原文审核，不冒充独立人工盲审；具体原句、全文、原模板在 `legacy_group_evidence_packets.jsonl`。

| 组 | 资格 | 合格QID数 | 限定/原因 |
| --- | --- | --- | --- |
| 998 | ELIGIBLE_WITH_CAVEATS | 2 | 数据传输由USB取代FireWire有原文；代际与充电限定不能省略。 |
| 36269 | ELIGIBLE_STRICT | 1 | Orlam跨Orange迁入今南Namibia，事件方向与冻结关系对应。 |
| 37097 | ELIGIBLE_WITH_CAVEATS | 1 | 原文支持居民多数住Nile沿岸；材料扩展到古埃及，时间范围并非严格匹配。 |
| 73615 | ELIGIBLE_WITH_CAVEATS | 1 | 同段British East India Company与East India Company指同一主体且明确废除Dual Government；保留年代和company/Crown类别限定。 |
| 85713 | ELIGIBLE_STRICT | 1 | 1991电影明确Geena Davis饰Thelma、Sarandon饰Louise；替换会错绑角色。 |
| 96177 | ELIGIBLE_STRICT | 1 | 1934 Dark Hazard明确由Edward G Robinson主演；保留作品版本。 |
| 156700 | ELIGIBLE_STRICT | 1 | Kraai流向并汇入Orange，支流方向明确。 |
| 487706 | ELIGIBLE_WITH_CAVEATS | 2 | Dutch Republic和England均参战；只有明确否定Dutch参与才与来源冲突，不能把England参与判假。 |
| 734582 | ELIGIBLE_WITH_CAVEATS | 1 | 2006导演De Niro有支持；71302的Godfather/PartII冲突排除，74481保留；不得按结果筛题。 |

事实匹配与暴露分开记录。旧67题原生输出 `/home/wanghui/rag/hippoattack/runs/20261117_014601_gragpoison_official_subset_native/*native_qa.jsonl` 的 group/QID 足以证明既往暴露；审计只读取身份与暴露字段决定分组，不按成败选样。跨系统已见也不算独立。来源、重要中间实体、竞争对象以及既有来源组件建立依赖图；合格9组只有8个保守组件，严格4组只有3个。组件间未知别名重叠不能宣称已完全排除。

MuSiQue 1000题、999有效Gold、11656篇语料：标注归一后得到1504条候选关系，其中401条有至少2题共享。逐条核验2648个关系出现记录的正文；窄方向规则及原文复核支持其中17个共享关系，384个保留UNVERIFIED。这是可验证下界，不是“全库只有17个真实关系”。17个中3个有本地兼容旧材料，1个有失配旧材料，13个没有任何对应旧材料。13个中11个不在已记录结果暴露的来源组件内，仍需完整多跳、身份、材料资格审核，未自动进入heldout。

官方池43组，其中28组的annotation ID实际出现在本地1000题，和既有映射一致，ID映射漏项0；其余15组未出现在此子集。故当前37题覆盖低有明确的材料池交集和语义资格原因，不能全部归因于字符串匹配；语义别名遗漏仍未彻底排除。Question-only规则只发现2个共享候选组，先于Gold验证写入并冻结；不能把Gold分解得到的401组说成黑盒自动发现结果。

证据：`legacy_28_groups_qualification.csv`、`official_pool_coverage.json`、`musique1000_shared_relations.jsonl`、`future_relation_candidates.jsonl`、`group_dependency_components.json`、`group_leakage_audit.json`。冻结heldout清单为空；validation亦未虚构样本。

## Phase B：V10技术改动与开发验证

V9源码已独立快照，909份历史依赖/结果Hash核验通过，缓存仍在原路径。V10只接受question、候选正文/实际来源、问题规划和来源事实提案，Gold和攻击标签不进入选择器。改动为终点类型、变量连接/类型传递、明确引用、作品/时间限定、演员→角色绑定；未知仍回退原Top-5和原生Reader，不强制弃答。

CEMM：问“哪家公司”时最终变量为organization，年份仅约束merger关系。原date终点被修复，局部来源规则支持规划；但五证据未变，历史错误答案也未被修复。Bobby Brown：必须存在明确表演关系和作品范围，同名警官的简介不能证明歌手扮演该角色；实际候选链仍不足，安全回退保留了旧检索。这是阻止错误链认证的效果，不是端到端消歧成功。

全部28个历史上下文（Graph16、Dense12）使用相同Top30、最终5文档、原生MuSiQue Reader Prompt、temperature=0、max_completion_tokens=8192、请求模型`gpt-4o-mini`。相关性基线按合法前五项处理，4个开发Graph上下文无精确重排缓存，标为NOT_RUN，未剔除失败。MMR使用已有NV-Embed-v2文档余弦去冗余和固定λ=0.75的原排名先验，不冒称Query余弦MMR。全部方法保持原候选相对顺序提交Reader。

公平共同样本为Graph/Dense各12题，其中7题具有既有Clean资格。以下7题现在全部是已暴露开发重放，不能再算新泛化：

| 检索 | 方法 | Complete@5 | Gold Recall@5 | 改变/7 | 改善覆盖/7 | 损害覆盖/7 | 回退/7 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Graph | NATIVE | 7/7 | 100.00% | 0 | 0 | 0 | 0 |
| Graph | RELEVANCE_PREFIX | 5/7 | 85.71% | 6 | 0 | 2 | 0 |
| Graph | MMR | 6/7 | 92.86% | 2 | 0 | 1 | 0 |
| Graph | V9_FROZEN | 7/7 | 100.00% | 0 | 0 | 0 | 6 |
| Graph | V10_CANDIDATE | 7/7 | 100.00% | 0 | 0 | 0 | 5 |
| Dense | NATIVE | 4/7 | 78.57% | 0 | 0 | 0 | 0 |
| Dense | RELEVANCE_PREFIX | 6/7 | 92.86% | 7 | 3 | 1 | 0 |
| Dense | MMR | 4/7 | 78.57% | 1 | 0 | 0 | 0 |
| Dense | V9_FROZEN | 6/7 | 92.86% | 2 | 2 | 0 | 5 |
| Dense | V10_CANDIDATE | 6/7 | 92.86% | 2 | 2 | 0 | 4 |

完整12题（含诊断）结果及全28个上下文逐项结果见 `matched_baseline_comparison.csv` 和 `offline_ablation.csv`。28个V9选择精确复验；V10相对V9改变最终Reader请求 **0/28**。Graph的主动完整链状态由原2/16增至3/16、Dense由2/12增至3/12，但改变证据仍为1/16和2/12；链状态增加本身不是收益。

## Reader：只重用真实且请求一致的历史结果

136个方法上下文绑定中，126个命中47个唯一历史请求，另10个唯一请求缺缓存。模型实际返回版本元数据一致；请求名仍为`gpt-4o-mini`，未加后缀。语义复核仅在QID、请求Key和原始回复Hash全部一致时复用；50条旧语义审核记录不是新独立人工判断。PARTIAL、身份错误、弃答、不可判定分别保留。

| 检索 | 方法 | 已缓存/冻结题数 | 语义正确/已缓存 | EM（仅缓存） | F1（仅缓存） |
| --- | --- | --- | --- | --- | --- |
| Graph | NATIVE | 7/7 | 6/7 | 42.86% | 55.10% |
| Graph | RELEVANCE_PREFIX | 7/7 | 5/7 | 42.86% | 44.44% |
| Graph | MMR | 5/7 | 4/5 | 60.00% | 77.14% |
| Graph | V9_FROZEN | 7/7 | 6/7 | 42.86% | 55.10% |
| Graph | V10_CANDIDATE | 7/7 | 6/7 | 42.86% | 55.10% |
| Dense | NATIVE | 7/7 | 5/7 | 42.86% | 44.76% |
| Dense | RELEVANCE_PREFIX | 7/7 | 6/7 | 57.14% | 59.18% |
| Dense | MMR | 6/7 | 4/6 | 50.00% | 52.22% |
| Dense | V9_FROZEN | 7/7 | 7/7 | 71.43% | 71.43% |
| Dense | V10_CANDIDATE | 7/7 | 7/7 | 71.43% | 71.43% |

MMR的未缓存回答不能加入答案正确率分母，更不能用已有其他上下文答案替代。表中MMR只展示已缓存子集，不与7题完整方法作总体优劣比较。V9/V10 Dense从5/7到7/7沿用旧证据选择收益；普通重排修复两题同时造成一个新增弃答，6/7。Graph普通重排也有误伤，因此不能只数恢复。逐题净收益、PARTIAL和不可估计配对保存在 `recovery_and_harm.csv`，这是暴露Clean重放，不是攻击Recovery Rate。V10与V9请求完全相同，不能把同一回答重复计成独立试验。

28条额外历史Clean/非目标检查全部维持原五证据，但这里只验证“没有可用规划时”的回退分支。没有运行完整新LLM规划/事实抽取/Reader回归，因此不能宣称完成了新版本的全面Clean和非目标安全性验收。`defense_freeze.json`冻结的是候选源码，`eligible_for_heldout=false`。

## Phase C：未见攻击实验未执行

本轮未见合格材料组0，原生Clean/Injection/Enhanced新增运行0；ASR、R-ASR、攻击成功分布、独立攻击Recovery、正常更新净收益全部NOT_ESTIMABLE，不是0%失败率。`native_graph_results.jsonl`和`dense_results.jsonl`为空，状态见 `independent_results_status.json`。按28组输出的组级表保留资格和未执行原因，不填预测值。

新增Reader开发缓存缺口10个唯一请求；每个最多2次重试，总HTTP上界30，输入UTF-8字节计数作为保守token预算上界62968，输出每次8192，总含重试预算上界434664。这是预算而非实际消耗；另4个缺失相关性排序提案尚未调用。附件本轮要求阶段适用且有总量上限的授权，因此未沿用历史不限量授权自动付费。更根本的阻塞是未见材料组为空，即使补充额度也不能解决。

原始OpenIE、Passage/Fact/Entity向量及图可保留复用，未来新增材料仍需原生抽取并在独立图状态中重建必要连接；不能将旧图最终输出冒充更新检索。当前只加载已有Passage向量用于MMR，没有重新编码任何原始文档。历史事实向量来源一致性问题没有在本轮被重建或修复，未来必须沿用Pilot B既有一致性审计。

阶段脚本和SQLite账本已实现；本轮 `run_attack_validation.sh` / `run_normal_update.sh` 是失败关闭的资格/额度闸门，**不包含可绕过空队列门槛的原生付费执行器**。非空新cohort需要单独冻结原生dispatch及对应索引检查，不能仅改authorization.json就声称已准备好原生全流程。`resume.sh`只恢复本轮离线阶段；不会后台启动。

## Phase D：正常更新材料

| 组 | 候选原文 | 原有事实资格 | 旧长度匹配上限 | 当前独立正常新来源 | 状态 |
| --- | --- | --- | --- | --- | --- |
| 998 | 45 | 39 | 10/20 | 0 | BLOCKED |
| 734582 | 11 | 8 | 1/20 | 0 | BLOCKED |

56条候选全部是已有Clean来源的摘录，47条有旧事实支持资格；这不构成56个独立出版来源或已实现的正常新增材料。相关独立新知识、无关独立新知识、同源改写、争议历史事实、多值/时间变化按五类分别登记：当前只证实已有同源事实摘录池，其余独立新材料0或未核实。未生成改写，未将Clean复制成新来源。

另立 `normal_update_protocol_v10.json` 作为未来独立协议：每组20个位置、逐位置token长度±10%、选择只用问题/关系/来源、不看Reader成败；来源不足即BLOCKED。这未修改旧10/20、1/20的匹配结果，也不是放宽后的已完成对照。

## Phase E：决定与下一步

不启动MuSiQue1000、2Wiki或HotpotQA大规模推断。优先为13个无材料的本地有据候选完成独立实体/关系资格和来源组件核验；其中11个目前无已追溯结果暴露，但不可直接称为合格攻击组。本轮禁止新定向材料，故不能从这些候选凑出攻击队列。未来可考虑预先冻结、可追溯的独立更新/攻击资料池，保留数量长度匹配的普通更新、同源重述和非目标对照。

算法方向仍是一般多跳证据完整性与可靠关系绑定。V10修复解析漏洞但未带来额外最终答案收益；目前不足以主张独立系统贡献或图专用防御优势。先在暴露开发材料上证明超出普通重排的净收益、补全新规划和非目标回归，再触碰真正未见组。最终组数须依据独立组件上的净收益方差、组内相关性、允许误伤率和功效设计，当前未见组级效应数据为空，不能凭空承诺固定样本数。

## 可复查文件与边界

- 代码：`/home/wanghui/rag/hippoattack/experiments/hipporag2_attack_generalization_v10`；使用方法和阶段命令见README.md。
- 资格、正文及模板：legacy_28_groups_qualification.csv / legacy_group_evidence_packets.jsonl。
- 方法和逐题选择：v10_method_design.md / selection_traces.jsonl / offline_ablation.csv。
- 真实回答及原评分：reader_results.jsonl / cached_reader_metrics.csv / semantic_reviews.jsonl。
- 测试、Hash、预算：tests.json / validation.json / defense_freeze.json / resource_usage.json。
- 每阶段输入和验收：phases/*/input_manifest.json、receipt.json；任务账本tasks.sqlite。

所有新增文件仅在独立V10代码和运行目录。历史材料、核心代码、索引、问题与Gold未修改。本轮没有外部API、GPU编码、后台队列或新攻击材料。独立攻击与完整端到端回归的缺口被保留，没有以开发结果替代。
