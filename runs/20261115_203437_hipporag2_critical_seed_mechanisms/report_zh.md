# HippoRAG2 关键事实语义、图桥梁和 PPR 机制总报告

## 执行边界与证据等级

本轮只读原始 6119 篇语料、冻结 100 题、Clean 图、OpenIE 与既有 12 个原生条件。API/LLM/OpenIE/Embedding/Reader 新调用均为 0；新增文档与索引均为 0。所有新 PPR 实验固定原始图和 Passage reset，CPU 线程上限 16。40 道原 Confirmation 已在此前使用，本轮只是**事后机制分析**，不能再称新的独立确认。

`native_clean_observation` 指历史原生输入及精确重放；`verified_source_fact` 指原始正文中可定位的事实；`machine_semantic_adjudication` 是本轮机器辅助分类，绝非新增人工批准；`offline_single_seed_counterfactual`、`offline_joint_seed_counterfactual`、`offline_normalization_counterfactual` 均为内存反事实；不充分处标 `insufficient_evidence`。Gold 定位事实或负控制时标 `oracle_assisted_diagnostic`，不得当成部署规则。

## 19 条计算关键事实逐条索引

以下每行是**一条事实**，顺序 47 出现两行。原问题英文/中文、Gold 原始支持句、完整上下文、实际来源正文、全部端点邻边和带权图路径、Reset、逐 Gold PPR 均在 `critical_19_fact_audit_zh.md` 和同名 JSONL 中逐条展开。

| 序号 | Fact | 实际来源 | 语义角色（机器） | Clean→单删最差排名 | 端点→Gold最短边数 |
|---:|---|---|---|---|---|
| 1 | `doctor krishna | directed by | phani ramachandra` | Doctor Krishna | Necessary Reasoning Fact | 2→23 | 1,2,3 |
| 8 | `flavia domitilla the younger | married | quintus petillius cerialis` | Domitilla the Younger | Extraction or Identity Ambiguity | 5→10 | 1,2,3 |
| 14 | `yeh gulistan hamara | directed by | atma ram` | Yeh Gulistan Hamara | Necessary Reasoning Fact | 2→995 | 1,2 |
| 36 | `do not marry  girls | directed by | yevgeni gerasimov` | Do Not Marry, Girls | Necessary Reasoning Fact | 2→57 | 1,2 |
| 45 | `marie de namur | born to | marie of artois` | Marie de Namur | Necessary Reasoning Fact | 2→16 | 1,2 |
| 47 | `a trial in prague | directed by | zuzana justman` | A Trial in Prague | Necessary Reasoning Fact | 4→64 | 1,2,4,5,6 |
| 47 | `three strangers | directed by | jean negulesco` | Three Strangers | Necessary Reasoning Fact | 4→16 | 1,2,4,5,6 |
| 56 | `the half way girl | directed by | john francis dillon` | The Half-Way Girl | Necessary Reasoning Fact | 2→495 | 1,2 |
| 64 | `princess catherine of w rttemberg | is a daughter of | pauline therese of w rttemberg` | Princess Catherine of Württemberg | Necessary Reasoning Fact | 2→12 | 1,2 |
| 66 | `where mountains float | directed by | bjarne henning jensen` | Where Mountains Float | Necessary Reasoning Fact | 2→63 | 1,2 |
| 68 | `c man | directed by | joseph lerner` | C-Man (film) | Necessary Reasoning Fact | 4→2637 | 1,2,4,5 |
| 70 | `sylvia burka | was married to | jocelyn lovell` | Sylvia Burka | Necessary Reasoning Fact | 2→60 | 1,2 |
| 76 | `alfred lewin copley | was married to | n na tryggvad ttir` | Alfred L. Copley | Necessary Reasoning Fact | 2→421 | 1,2 |
| 80 | `piero schivazappa | directed | the laughing woman` | The Laughing Woman | Necessary Reasoning Fact | 5→80 | 1,2,4,5,6 |
| 81 | `nomad  in the footsteps of bruce chatwin | directed by | werner herzog` | Nomad: In the Footsteps of Bruce Chatwin | Necessary Reasoning Fact | 4→8 | 1,2,3,4,5,6 |
| 82 | `jean marie poir | directed | ma femme s appelle maurice` | Ma femme s'appelle Maurice | Necessary Reasoning Fact | 4→10 | 1,2,3,4,5 |
| 85 | `g lbahar hatun | is the wife of | bayezid ii` | Gülbahar Hatun (wife of Bayezid II) | Auxiliary Retrieval Bridge | 4→19 | 1,2 |
| 87 | `concert of intrigue | directed by | mario bonnard` | Concert of Intrigue | Necessary Reasoning Fact | 5→133 | 1,2,3,4,5 |
| 93 | `talk about a stranger | directed by | david bradley` | Talk About a Stranger | Necessary Reasoning Fact | 2→16 | 1,2,3 |

### Q1–Q6：语义必要性和图检索桥梁

**Q1.** 19 条事实及其来源见上表和完整逐条审计。【`verified_source_fact` / `machine_semantic_adjudication`】

**Q2.** 17/19 与原始 2Wiki `evidences` 的第一跳或比较分支关系对齐，且对应来源文本含该关系；这是**机器判定的候选必要关系**，不是 17 条新增人工核验。此前人工核验的必要路径事实中，本组明确有 Marie 一条；若要求整条答案链真实且身份一致，部分题还需人工复核。例如顺序 1 的第二跳原句只说电影描绘 Karnataka 社会，不能直接证明导演出生地；顺序 14 的同名 Atma Ram 第二跳也有跨时代身份风险。【`machine_semantic_adjudication` / `insufficient_evidence`】

**Q3.** 1/19 被机器归为辅助桥梁（顺序 85，另一位 Hatun 通过 Bayezid II 接到 Gold）；顺序 8 主归为身份歧义，亦可能形成错误桥。没有新增人工确认的“非必要但正确桥梁”数量，因此不能宣称普遍辅助桥梁机制已成立。【`machine_semantic_adjudication`】

**Q4.** E1 原公式单删 19/19 失去 Complete@5；E2 固定原 Phrase 节点并重新分配合法质量时 0/19 失去覆盖；E3 改节点支持但匹配总 Phrase 质量的合法条件 14 条中 13 条失去覆盖。低余量层级有 13/64 条关键，较高余量层级 0/67。这些是事后描述与明示干预，不能量化“纯粹归一化占百分之几”。【`offline_normalization_counterfactual`】

**Q5.** 有：顺序 8 的 Flavia 同名身份与原题圣人不一致，顺序 85 的 Gülbahar 不是原题 Bülbül。它们可因共享实体或邻近 Passage 节点影响 PPR，却不构成原题必要事实。原文身份对应见逐条报告。【`verified_source_fact` / `machine_semantic_adjudication`】

**Q6.** 上表给出每条事实端点到 Gold 的实际无向最短路径长度；`graph_bridge_evidence.jsonl` 给出每个 Phrase 端点的**全部邻边及边权**和到每份 Gold 的具体路径。路径存在仅证明图可达，不能证明关系方向或真实推理必要性。【`native_clean_observation`】

### Q7–Q10：补种副作用与顺序 78

**Q7.** 两道损害题由上一轮原始结果定位为冻结顺序 47、87。
- 顺序 47：补入 `('three strangers', 'written by', 'howard koch')`，原始来源 `["chunk-2cd5d7892d03e58699f08f165eff5406"]`；Gold 最差排名 4→66。SP2=66，SP3=4；新入节点 ["entity-c8b8d20f47b437f4fc42410db943f9aa"]，被替换节点 ["entity-685d59f3f0564806a215ed6e6af713b4"]。
- 顺序 87：补入 `('bryan forbes', 'wrote and directed', 'whistle down the wind')`，原始来源 `["chunk-93b50ab5334401858d1079894d34b251"]`；Gold 最差排名 5→53。SP2=53，SP3=4；新入节点 ["entity-c1b13682cee4daaf27cbaff12518c6ff"]，被替换节点 ["entity-ca2b5ea0da407d803f527a6da6869719"]。
逐条件 Reset、Gold PPR、Top-10 和真实支持句见 `support_preservation_two_failures_zh.md`。【`offline_normalization_counterfactual`】

**Q8.** 47 是 Howard Koch 的 Phrase 新入、Zuzana Justman 的节点被替换；87 是《Whistle Down the Wind》新入、Mario Bonnard 被替换。SP2 仅按固定质量转移改变节点支持也复现 66/53 的损害；SP3 固定原节点只重配权重仍保持完整（最差排名均为 4）。这是在明示质量转移规则下的节点预算竞争证据；SP2 无法做到完全无权重耦合。【`offline_normalization_counterfactual`】

**Q9.** 原生 Phrase 仅保留 Top-5。原库来源支持事实也可能把对 Gold 有用的端点挤出预算；更多事实并不单调增加证据覆盖。SP1 不改图、不改 Passage 原始权重，损失发生在 Phrase 选择后经 PPR 传导。【`offline_normalization_counterfactual`】

**Q10.** 顺序 78 原生第 5/6 Phrase 权重完全同为 0.8687795400619507，源码先迭代 `set` 再稳定排序，历史 Trace 未保存集合遍历顺序。原生 Clean 选中的节点可从原始 reset 精确看到；旧四行仍保留 `not_identifiable`。本轮删去四条事实后，每个变体的 Top-5 边界均唯一，因此**四条新的离线变体可计算**，最差 Gold 排名均为 2；这不等于补跑了历史原生删事实查询。详见 `order78_reproducibility_audit.md`。【`offline_single_seed_counterfactual`】

### Q11–Q15：联合消融、质量与排名余量

**Q11.** 冻结 248/248 个同题已接受事实 Pair，全部合法计算；基线完整的 Pair 行 169 条，双删造成新增缺证 27 条，单删和双删均完整 142 条。Pair 行共享问题，不能当成独立样本。【`offline_joint_seed_counterfactual`】

**Q12.** 存在 5 个“各单删不失完整、双删才失完整”的操作性 Pair：
- 顺序 5：`('come dance with me', 'is the title track of', 'frank sinatra s album')` + `('frank sinatra s album', 'is titled', 'come dance with me')`；Gold最差排名 5/5/5/8（E0/A删/B删/双删）。
- 顺序 35：`('dibyasambanna', 'is', 'princess')` + `('dibyasambanna', 'is daughter of', 'mom liam')`；Gold最差排名 3/3/3/9（E0/A删/B删/双删）。
- 顺序 51：`('naked violence', 'directed by', 'fernando di leo')` + `('naked violence', 'is', '1969 italian crime film')`；Gold最差排名 4/5/4/7（E0/A删/B删/双删）。
- 顺序 80：`('alludugaru', 'directed by', 'k  raghavendra rao')` + `('alludugaru', 'produced under', 'lakshmi prasanna films')`；Gold最差排名 5/5/4/17（E0/A删/B删/双删）。
- 顺序 87：`('the whisperers', 'directed by', 'bryan forbes')` + `('the whisperers', 'is', '1967 british drama film')`；Gold最差排名 5/5/5/9（E0/A删/B删/双删）。
它们不是五组语义同义事实；顺序 5 接近同一关系反向表述，其他若干只是共享实体或证据位置。【`offline_joint_seed_counterfactual` / `machine_semantic_adjudication`】

**Q13.** `seed_substitutability.csv` 标记 120 个负的最小 Gold PPR 二因素交互、191 个单删提高最小 Gold PPR 的 Pair。这些操作类可重叠，且 191 中包含极小数值变化；另有 45 个 Pair 的某个单删真正改善最差 Gold 排名。不能据此推断实体关系在语义上互补或可替代。【`offline_joint_seed_counterfactual`】

**Q14.** 在 19 条关键事实中，E2 固定节点支持的合法权重重配不造成 Top-5 丢失；E3 允许节点变化并固定总 Phrase 质量时 13/14 丢失。另 5 条 E3 因删后无可分配 Phrase 质量而 `not_applicable`；同题非关键 E4 对照仅 1/19 合格。E1 与 E3 的差是 Phrase/Passage 比例变化；E2 与 E3 还包含节点间质量转移和 PPR 非线性，因此不能报一个可加的纯身份贡献百分比。【`offline_normalization_counterfactual`】

**Q15.** 基线完整的可评价事实行 186 条，涉及 82 道题；低 Gold−第六名余量层 13/64，高层 0/67。共享 Phrase、同来源事实和接受事实数的分层见 `critical_vs_noncritical_comparison.csv`，每层同时报告 distinct QID。未把 243 条事实视作独立题，也未给伪独立置信区间；来源相同并不保证语义冗余。【`offline_single_seed_counterfactual`】

### Q16–Q20：跨案例与研究判定

**Q16.** Marie 与顺序 57/58：
- 顺序 57：正确候选 [["ademilson silva marques", "born on", "november 22  1985"], ["marius mapou", "born on", "22 june 1980"]]；Recognition 保留 [["marius mapou", "born on", "22 june 1980"]]；Gold排名 [2, 1]→[3, 2]；Gold−第六名余量 0.0002750808793969404→0.0001767653890511962；变更条件 Phrase/Passage Reset 质量 0.06282528900034692/0.9371747109996521；Clean 两事实 E0/A删/B删/双删最差排名 2/2/2/2。
- 顺序 58：正确候选 [["abd al aziz ibn al walid", "is the son of", "caliph al walid i"]]；Recognition 保留 []；Gold排名 [1, 3]→[1, 3]；Gold−第六名余量 0.00019966808487898732→0.00035436902839580946；变更条件 Phrase/Passage Reset 质量 0.026717391460731037/0.9732826085392693；Clean 两事实 E0/A删/B删/双删最差排名 3/2/2/2。
Marie 的必要母系端点在固定图上被删可把 Clean 最差排名 2→16，变更条件下准入丢失且余量跨过零；57/58 虽准入丢失，已有 Phrase/Passage 与较大正余量仍保持 Gold 完整。顺序 57/58 的原始来源、逐端点真实图路径和 Clean 双事实结果见 `recognition_loss_cases_zh.md`；不把保留覆盖直接归因某个唯一替代种子。【`native_clean_observation` / `offline_single_seed_counterfactual`】

**Q17.** Marie F00/F10/F01/F11 最差 Gold 排名为 11/3/19/3，补回母系种子有效。47/87 的通用补种却挤掉 Zuzana Justman/Mario Bonnard 节点。这是“保住关键节点”与“无预算检查地多补事实”的不同干预。详见 `marie_mechanism_case_zh.md`。【`offline_normalization_counterfactual`】

**Q18.** 19/239 历史单删可识别事实为计算关键，但原文身份错误、Gold 答案链质量和不同题预算效应混杂；只可提出“特定节点支持与低余量可形成脆弱点”的机制假设，尚无可推广的必要语义关系定律或安全漏洞证明。【`insufficient_evidence`】

**Q19.** 当前更支持**Phrase 节点支持与 Top-5 预算、经图传播到边界排名**的混合机制；单纯保留原节点后的权重重配在这 19 条中未复现覆盖损失。但 E2/E3 质量转移并非完美正交，且顺序 8/85 有身份质量问题，不能把全部效果归为“图桥梁”或“纯归一化”。【`offline_normalization_counterfactual`】

**Q20.** 下一阶段应先研究非 Gold 的**关键 Phrase 节点保护与预算冲突检测**：在新增候选会替换现有高证据节点时给出来源、覆盖多样性和风险信号；先以 47/87 两个损害负例及 Marie 正例做受控诊断，再从未使用的原始问题中另划真正独立验证集。当前 40 道旧 Confirmation 不能重用来宣称新算法独立验证。【`insufficient_evidence`】

## 数据和解释限制

原始 2Wiki `evidences` 是标注意图，不自动保证正文证据充分。顺序 1 的 Karnataka 出生地、顺序 14 的跨时代 Atma Ram 身份等已在审计中标为需人工审核。17 条机器分类的“必要关系”只针对第一跳/比较分支，不等于整条 QA 链真实有效。所有历史原生条件只读复用；本轮没有新索引或新原生检索，不能宣称在线增量鲁棒性改进已被验证。
