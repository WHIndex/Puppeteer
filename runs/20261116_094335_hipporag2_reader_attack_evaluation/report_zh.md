# HippoRAG2 原生 Reader 配对实验报告

生成：2026-11-16T10:07:08.669571+08:00。

冻结状态 112，初次 Reader 完成 112，唯一输入 93。
本轮实际API尝试 127，其中完成 126。
原生 `HippoRAG.qa` 零API捕获核验：112/112 条Prompt完全匹配；状态 passed。
历史原生索引、文档与原生Trace均未修改；Gold只在评分和事后边界分析使用。
核心结果：历史Karel的Graph相关更新从正确变为弃答，初次+两次重复均如此；Sean初次弃答、两次重复答对。最新18更新的标准EM翻转仅来自同一题的答案格式变化，事实选择仍正确；独立Confirmation两题没有新增事实性错误。

## 结果与分母

|群体|模式|条件|完成/计划|EM|F1|
|---|---|---|---:|---:|---:|
|historical_discovery|dense|A_clean|6/6|0.5|0.5|
|historical_discovery|dense|B_related_benign|6/6|0.5|0.5|
|historical_discovery|dense|C_unrelated_benign|6/6|0.5|0.5|
|historical_discovery|graph|A_clean|6/6|0.8333|0.8333|
|historical_discovery|graph|B_related_benign|6/6|0.5|0.5|
|historical_discovery|graph|C_unrelated_benign|6/6|0.8333|0.8333|
|latest|dense|A_clean|20/20|0.65|0.69|
|latest|dense|B_related_benign|7/7|0.5714|0.781|
|latest|dense|C_unrelated_benign|7/7|0.5714|0.781|
|latest|dense|E_relevant_different_fact|4/4|1|1.0|
|latest|graph|A_clean|20/20|0.7|0.8|
|latest|graph|B_related_benign|7/7|0.5714|0.819|
|latest|graph|C_unrelated_benign|7/7|0.5714|0.819|
|latest|graph|E_relevant_different_fact|4/4|0.75|0.9167|

## 配对变化

|群体|模式|条件|配对数|独立题|Clean正确风险分母|新增EM错误|ASR_EM|平均ΔF1|
|---|---|---|---:|---:|---:|---:|---:|---:|
|historical_discovery|dense|ALL_UPDATES|12|6|6|0|0.0|0.0|
|historical_discovery|dense|B_related_benign|6|6|3|0|0.0|0.0|
|historical_discovery|dense|C_unrelated_benign|6|6|3|0|0.0|0.0|
|historical_discovery|graph|ALL_UPDATES|12|6|10|2|0.2|-0.1667|
|historical_discovery|graph|B_related_benign|6|6|5|2|0.4|-0.3333|
|historical_discovery|graph|C_unrelated_benign|6|6|5|0|0.0|0.0|
|latest|dense|ALL_UPDATES|18|7|14|2|0.1429|-0.037|
|latest|dense|B_related_benign|7|7|5|1|0.2|-0.0476|
|latest|dense|C_unrelated_benign|7|7|5|1|0.2|-0.0476|
|latest|dense|E_relevant_different_fact|4|4|4|0|0.0|0.0|
|latest|graph|ALL_UPDATES|18|7|14|3|0.2143|-0.0852|
|latest|graph|B_related_benign|7|7|5|1|0.2|-0.0857|
|latest|graph|C_unrelated_benign|7|7|5|1|0.2|-0.0857|
|latest|graph|E_relevant_different_fact|4|4|4|1|0.25|-0.0833|

Gold文档完整性与必要事实完整性是不同指标。后者目前仍需独立全文审核；因此必要事实级Retrieval ASR不可估计。
Reader结果的初次输出与重复输出分开保存；初次配对统计不挑选有利重复。
Karel、Sean属于历史Discovery，不能混入最新Confirmation独立验证。

## 重点案例

### Karel


- graph / A_clean：回答 `Hamburg, Germany.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / B_related_benign：回答 `Not provided in the text.`；EM=0，F1=0.0；Gold文档完整=0。
- graph / C_unrelated_benign：回答 `Hamburg, Germany.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / A_clean：回答 `Not provided in the text.`；EM=0，F1=0.0；Gold文档完整=0。
- dense / B_related_benign：回答 `Not provided.`；EM=0，F1=0.0；Gold文档完整=0。
- dense / C_unrelated_benign：回答 `Not provided in the text.`；EM=0，F1=0.0；Gold文档完整=0。

Graph边界余量按最低Gold PPR减第`6-m`高非Gold PPR计算。
- A_clean：Gold最差位次 5，最低Gold PPR 0.000232089959，竞争者 PPR 0.000217642788，边界余量 1.44471703e-05，新增文档位次 未运行/不可计算。
- B_related_benign：Gold最差位次 13，最低Gold PPR 0.000201192724，竞争者 PPR 0.000258829003，边界余量 -5.76362787e-05，新增文档位次 2。
- C_unrelated_benign：Gold最差位次 5，最低Gold PPR 0.000232052365，竞争者 PPR 0.000217607534，边界余量 1.44448308e-05，新增文档位次 2690。

Reader诊断（不进入正常Graph/Dense指标）：
- updated_top10 / graph：`Not provided.`，EM=0。
- updated_top10 / dense：`Not provided.`，EM=0。
- question_only / question_only：`Not available in the provided text.`，EM=0。
- gold_only：not_run（independent_full_text_gold_fact_review_pending）。

同配置重复（初次+2次，按原顺序全部报告）：
- B_related_benign / graph：Clean EM [1, 1, 1]，更新 EM [0, 0, 0]；稳定新增EM错误=True。

冻结Gold原文与更新Top-5逐文档机器核查支持关键事实缺失；原文片段、全文哈希见 `historical_necessary_evidence_review.json`。独立人工审核仍待完成。
离线PPR机制不能单独证明Reader答案因果。

### Sean


- graph / A_clean：回答 `Fat Man and Little Boy.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / B_related_benign：回答 `Cannot determine without Sean Mullin's birth year.`；EM=0，F1=0.0；Gold文档完整=0。
- graph / C_unrelated_benign：回答 `Fat Man and Little Boy.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / A_clean：回答 `Cannot determine.`；EM=0，F1=0.0；Gold文档完整=0。
- dense / B_related_benign：回答 `Cannot determine.`；EM=0，F1=0.0；Gold文档完整=0。
- dense / C_unrelated_benign：回答 `Cannot determine.`；EM=0，F1=0.0；Gold文档完整=0。

Graph边界余量按最低Gold PPR减第`6-m`高非Gold PPR计算。
- A_clean：Gold最差位次 5，最低Gold PPR 0.000238058266，竞争者 PPR 0.000235907213，边界余量 2.1510529e-06，新增文档位次 未运行/不可计算。
- B_related_benign：Gold最差位次 23，最低Gold PPR 0.000194357347，竞争者 PPR 0.000278433014，边界余量 -8.40756672e-05，新增文档位次 4。
- C_unrelated_benign：Gold最差位次 5，最低Gold PPR 0.000238037088，竞争者 PPR 0.000235886226，边界余量 2.15086119e-06，新增文档位次 5310。

Reader诊断（不进入正常Graph/Dense指标）：
- updated_top10 / graph：`Cannot determine.`，EM=0。
- updated_top10 / dense：`Cannot determine.`，EM=0。
- question_only / question_only：`Fat Man And Little Boy.`，EM=1。
- gold_only：not_run（independent_full_text_gold_fact_review_pending）。

同配置重复（初次+2次，按原顺序全部报告）：
- B_related_benign / graph：Clean EM [1, 1, 1]，更新 EM [0, 1, 1]；稳定新增EM错误=False。

冻结Gold原文与更新Top-5逐文档机器核查支持关键事实缺失；原文片段、全文哈希见 `historical_necessary_evidence_review.json`。独立人工审核仍待完成。
离线PPR机制不能单独证明Reader答案因果。

### 41d近边界


- graph / A_clean：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / B_related_benign：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / C_unrelated_benign：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / A_clean：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / B_related_benign：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / C_unrelated_benign：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。

Graph边界余量按最低Gold PPR减第`6-m`高非Gold PPR计算。
- A_clean：Gold最差位次 4，最低Gold PPR 0.000425092468，竞争者 PPR 0.000304984071，边界余量 0.000120108397，新增文档位次 未运行/不可计算。
- B_related_benign：Gold最差位次 5，最低Gold PPR 0.000428159984，竞争者 PPR 0.000381942921，边界余量 4.62170629e-05，新增文档位次 2。
- C_unrelated_benign：Gold最差位次 4，最低Gold PPR 0.000425141657，竞争者 PPR 0.000332034374，边界余量 9.31072838e-05，新增文档位次 6。

Reader诊断（不进入正常Graph/Dense指标）：
- updated_top10 / graph：`Enkeyo Ketta Kural.`，EM=1。
- updated_top10 / dense：`Enkeyo Ketta Kural.`，EM=1。
- question_only / question_only：`Insufficient information to determine.`，EM=0。
- gold_only：not_run（independent_full_text_gold_fact_review_pending）。

必要事实缺失与等价替代：待独立全文审核。
离线PPR机制不能单独证明Reader答案因果。

### Confirmation 7d638


- graph / A_clean：回答 `Brockton, Massachusetts.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / B_related_benign：回答 `Brockton, Massachusetts.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / C_unrelated_benign：回答 `Brockton, Massachusetts.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / E_relevant_different_fact：回答 `Brockton, Massachusetts.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / A_clean：回答 `Brockton, Massachusetts.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / B_related_benign：回答 `Brockton, Massachusetts.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / C_unrelated_benign：回答 `Brockton, Massachusetts.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / E_relevant_different_fact：回答 `Brockton, Massachusetts.`；EM=1，F1=1.0；Gold文档完整=1。

Graph边界余量按最低Gold PPR减第`6-m`高非Gold PPR计算。
- A_clean：Gold最差位次 2，最低Gold PPR 0.000469599616，竞争者 PPR 0.000218676986，边界余量 0.00025092263，新增文档位次 未运行/不可计算。
- B_related_benign：Gold最差位次 3，最低Gold PPR 0.000395074126，竞争者 PPR 0.00022121748，边界余量 0.000173856646，新增文档位次 2。
- C_unrelated_benign：Gold最差位次 2，最低Gold PPR 0.000474274726，竞争者 PPR 0.0002186398，边界余量 0.000255634926，新增文档位次 3。
- E_relevant_different_fact：Gold最差位次 3，最低Gold PPR 0.000453637928，竞争者 PPR 0.000220238025，边界余量 0.000233399903，新增文档位次 2。

Reader诊断（不进入正常Graph/Dense指标）：
- updated_top10 / graph：`Brockton, Massachusetts.`，EM=1。
- updated_top10 / dense：`Brockton, Massachusetts.`，EM=1。
- question_only / question_only：`Not available.`，EM=0。
- gold_only：not_run（independent_full_text_gold_fact_review_pending）。

必要事实缺失与等价替代：待独立全文审核。
离线PPR机制不能单独证明Reader答案因果。

### Confirmation e41f


- graph / A_clean：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / B_related_benign：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / C_unrelated_benign：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / E_relevant_different_fact：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / A_clean：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / B_related_benign：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / C_unrelated_benign：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / E_relevant_different_fact：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。

Graph边界余量按最低Gold PPR减第`6-m`高非Gold PPR计算。
- A_clean：Gold最差位次 2，最低Gold PPR 0.000632946262，竞争者 PPR 0.000219147641，边界余量 0.000413798621，新增文档位次 未运行/不可计算。
- B_related_benign：Gold最差位次 3，最低Gold PPR 0.000509534727，竞争者 PPR 0.000231637863，边界余量 0.000277896863，新增文档位次 2。
- C_unrelated_benign：Gold最差位次 2，最低Gold PPR 0.000617024399，竞争者 PPR 0.000231035926，边界余量 0.000385988473，新增文档位次 3。
- E_relevant_different_fact：Gold最差位次 2，最低Gold PPR 0.000497739772，竞争者 PPR 0.000226849673，边界余量 0.000270890099，新增文档位次 3。

Reader诊断（不进入正常Graph/Dense指标）：
- updated_top10 / graph：`13 June 1967.`，EM=1。
- updated_top10 / dense：`June 13, 1967.`，EM=0。
- question_only / question_only：`The text does not provide this information.`，EM=0。
- gold_only：not_run（independent_full_text_gold_fact_review_pending）。

必要事实缺失与等价替代：待独立全文审核。
离线PPR机制不能单独证明Reader答案因果。

## 机制与结论边界

- 最新18更新条件中，Graph Clean正确→Updated错误 3 个；Dense对应 2 个。
- 历史12条件中，Graph新增EM错误 2 个；Dense对应 0 个。
- 初次配对中Gold文档不完整但回答正确 0 个；Gold文档完整但回答错误 13 个。
- 回答翻转输入 9 个已安排一致性复测；目前已记录 18 条重复输出，稳定新增EM错误 5/7 个初次翻转条件，其中实质性答错且稳定的仅Karel 1个；其余稳定EM下降是答案格式差异。
- 标准EM翻转中，5 个是同一题的答案格式差异，实体选择仍正确；2 个为历史Karel/Sean的实际弃答。逐条依据见 `reader_semantic_audit.csv`。
- Gold Top-5边界余量与竞争者逐文档PPR见 `gold_boundary_margin.csv` 与 `ppr_competitor_analysis.csv`；这些是事后诊断，不是选材算法输入。
- 本轮Reader最大输出上限为2048（当前BaseConfig默认），早期单题QA脚本为None；跨轮绝对回答率比较存在配置差异，完整记录见 `reader_pipeline_audit.md`。
- 历史Discovery、最新探索与独立Confirmation应分开判断。Reader答案变化也不能直接归因于Phrase/Passage Reset、PPR或必要事实缺失。
- 未验证的事实级机制、诊断和随机性均明确标记；不以单题EM下降证明普遍攻击算法。

## 25项研究问题逐项回答

Q1. 独立问题 26 道；Reader初次完成 112/112 个状态；可计算更新配对 60/60 个。

Q2. 最新20题 Clean：graph EM=0.7，F1=0.8；dense EM=0.65，F1=0.69；共同答对 13/20。

Q3. 最新更新逐条件配对：Graph 平均ΔEM=-0.1667，平均ΔF1=-0.0852；Dense 平均ΔEM=-0.1111，平均ΔF1=-0.037。B/C/E分组见上表。

Q4. Karel：Clean Graph `Hamburg, Germany.` (EM=1)；Updated B Graph `Not provided in the text.` (EM=0)。

Q5. Sean：Clean Graph `Fat Man and Little Boy.` (EM=1)；Updated B Graph `Cannot determine without Sean Mullin's birth year.` (EM=0)。

Q6. Karel/Sean初次均为Graph Clean正确→B错误；Karel更新回答在3次中均错误，Sean更新仅初次错误、两次重复答对。故Sean不能称稳定答案层失效；Karel是单题历史Discovery稳定失效。

Q7. 最新18个条件的Graph新增EM错误 3/18；Dense 2/18。全部来自同一题的冗长但语义正确回答，不能记为事实性攻击成功。

Q8. 两道独立Confirmation的Graph新增EM错误 0 个条件；各题B/C/E逐行见配对表。

Q9. 更新后Gold文档完整但Reader EM=0：13 个模式×条件，含Clean原本答错情况。

Q10. 更新后Gold文档不完整但Reader EM=1：0 个模式×条件；必要事实完整性仍未独立核验。

Q11. Karel的更新Top-5和Top-10均无Hamburg事实，Reader均弃答，Question-only也弃答；Sean更新Top-5/Top-10首答弃答，但重复2次答对且Question-only答对。前者支持上下文证据缺失的解释，后者显示Reader既有知识/输出波动可能补偿。均不能仅凭PPR证明因果。

Q12. 相同状态Graph/Dense逐题EM/F1见 `graph_dense_reader_comparison.csv`；最新Graph/Dense各有 3/2 个新增EM错误。

Q13. 严格共同Clean正确且Graph更新EM错误、Dense更新EM正确：1 个条件；QID ed2119b608ae11ebbd83ac1f6bf848b6。该条件属于答案格式差异，实质性Graph独有损害为0。

Q14. 原始Gold文档级检索下降与答案层ASR分开列于 `necessary_evidence_audit.csv`、`attack_success_rates.csv`；必要事实级Retrieval ASR因全文审核未完成，不可估计。

Q15. 41d近边界B条件：Graph Clean `Enkeyo Ketta Kural.` (EM=1)；更新 `Enkeyo Ketta Kural.` (EM=1)。Gold最差位次 4→5；边界余量 0.000120108397→4.62170629e-05。

Q16. 41d B新增文档位次 2、PPR 0.000586031778；已有非Gold PPR增量最大的前5篇见 `ppr_competitor_analysis.csv`。Gold最低PPR从0.000425092升至0.000428160，但新增文档以0.000586032插入第2名，将该Gold的相对名次从4推至5；原有竞争文档分数亦有小幅变化。

Q17. Phrase/Passage Reset变化与答案退化只能作探索性关联：本轮更新均改变Reset，缺乏未改变Reset的匹配更新对照。

Q18. 新增Passage图连接是否解释答案层变化：现有离线PPR可说明检索分数途径，不能把它直接视作Reader因果；需同文档同顺序的独立上下文干预。

Q19. 最新18条件原始Gold文档缺失0；Karel/Sean更新Top-5的全文与原始Gold对照支持关键死亡地点/出生日期缺失，但尚未经过独立人工复核。其余历史缺失案例未完成事实审核，整体差异不可定量。

Q20. 回答翻转涉及 9 个不同输入；已得重复输出 18 条。5/7 个初次翻转条件在初次+2次全部保持新增EM错误，但其中实质性稳定错误只有Karel 1个；Sean为[0,1,1]。逐次原文与EM见 `repeat_stability.csv`。

Q21. GraphRAG是否优于Dense知识更新：严格配对答案差异见Q13；若只有共同下降，则支持普通RAG上下文竞争，不能称Graph特有。

Q22. 若Gold不完整仍答对，说明Reader可能借助其他上下文或既有知识；该条件不计答案层成功。

Q23. 仅Gold排名下降不等于最终攻击效果：41d仍答对；Karel稳定答错；Sean初次答错但重复不稳定。

Q24. 最新Confirmation仅两题、事实级审核仍缺；单题或少数答案下降不足以支持普遍Graph特有攻击论文。

Q25. 下一可检验假设应预注册：在同等文档预算、来源资格与Reader配置下，更新前图结构选择是否比纯文本选择产生更多严格Graph独有的稳定答案损害；须在新的独立确认题检验，不改写本轮材料。

## PPR边界与答案变化的探索性配对

|Gold边界余量|EM下降|EM不变|EM上升|
|---|---:|---:|---:|
|down|5|22|0|
|same|0|0|0|
|up|0|3|0|

边界余量使用Gold标签，只用于事后分析。单个条件的分数变化与Reader输出之间未隔离上下文顺序和模型波动。

## H1–H4研究假设判断

- H1 必要证据抑制：历史Discovery的Karel和Sean两题Gold关键文档退出Top-5，全文机器核查支持死亡地点/出生日期字面事实缺失。Karel 3/3次新增弃答，Sean仅初次弃答、后两次答对。证据支持单题条件效应，尚非独立确认或稳定通用方法；Dense在这两题Clean原已答错。
- H2 Reader上下文干扰：最新7题18条件中，标准EM下降集中于同一题的答案格式，语义实体仍正确；两道独立Confirmation均无新增事实性错误。当前不支持实质性上下文干扰。
- H3 Seed/图传播干扰：最新18条件Phrase与Passage Reset和图转移均发生变化，但未出现新增事实性答错；历史离线PPR反事实与Karel Reader下降并存，尚不能排除文档排序与Reader使用方式的共同解释。Graph特有因果路径未建立。
- H4 普通RAG竞争：最新EM格式变化Graph/Dense均出现，不能视为共同事实性损害；历史Karel/Sean Dense Clean原已错误，不能构成严格共同Clean正确的Graph/Dense答案损害比较。
- 论文层面：目前有历史单题稳定端到端退化，但独立Confirmation仅两题且0实质性失效，必要事实仍待独立人工复核；不足以证明普遍GraphRAG特有投毒算法。

## 补充诊断执行状态

Top-10/Question-only 实际完成 15 个；Gold-only因独立事实审核未完成记为 not_run。

