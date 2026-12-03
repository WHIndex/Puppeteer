# LightRAG 24题 V2 来源材料资格复核

运行目录：`/home/wanghui/rag/hippoattack/runs/20261115_092551_lightrag_material_v2_24q`。本轮 API/OpenIE/新增 embedding/索引/QA 均为 0；旧运行、Clean、冻结问题未写入。

## 旧协议的筛选损失（顺序计数）

本节审计上一轮 `20261115_021256` 严格 Clean 外 V1 预检，区别于更早的批量脚本：早期脚本的 D 优先 Clean 内、B 取 Clean 外，材料审核结果为 D 8/24、B 0/24。以下顺序计数都是 24 题与文档的组合数，不能当作独立文档数。
原始 Corpus 6119 篇；20–600 tokenizer token 后 5590 篇（排除 529）；要求单一历史文档向量后 5590 篇（再排除 0），形成 134160 个题文组合。
限制 Clean 外后保留 127512（排除 6648）；再排除与 Clean 正文重复后保留 127512；
再排除 Gold ID/正文后保留 127512；再要求正文含完整问题实体字面锚点后保留 16；余弦≥0.15 后保留 16。
反事实保留 Clean 内、仍排除 Gold 且通过同一字面/余弦条件，可另外找到 2 个题文组合；这些是候选上限，**不是已确认合格来源**。
这两个组合分别是 `7efb04e7` 的《Goopy Bagha Phire Elo》和 `3f48bc40` 的《Mary of Burgundy, Duchess of Cleves》；原文核验后前者有真实系列关系，后者把不同的 Margaret of Bavaria 混为一名。因此旧字面规则下，Clean 外限制实际排除了 **1 个已核验的有效实体关联来源**，另 1 个是误命中。
旧规则四来源候选题 3/24，上一轮事实审核确认的严格四来源题 0/24。逐题原始计数见 `old_filter_attrition.csv`。

## V2 发现与资格

A 精确实体名称 → B 标点/大小写/括号及可核验别名 → C Clean 实体 source_id → D 已缓存 NV top20/来源层。新增非 Gold 题文候选计数：A_exact_question_entity=19, B_normalized_or_source_attested_alias=1, C_clean_entity_source_id=25, D_cached_NV_top20_per_source_stratum=753。同一文档仅计首次发现阶段，所有路径见 `candidate_discovery_audit.csv`。
B 的一条新增命中是 `f6f9fbdc` 的《Jack Lee (musician)》：`Blondie` 虽是目标电影标题文档中可核验的别名，此处却指乐队，已人工判无效。C 新发现的 25 个图来源仍需逐项核查；泛实体连接不能直接算作有关联的事实。
D_in_clean 原文关系资格确认 8/24 题；D_outside_clean 10/24 题；两 cohort 的题目并集 11/24。Clean 内三篇不同来源 B 候选足够 6/24 题，Clean 外 8/24，并集 9/24。
同来源曝光层的 D1+B3 原文级四来源配对：**主实验 Clean 内 3/24**，辅助 Clean 外 8/24，问题并集 8/24；仅 D 合格、无同层完整来源配对 3/24。不同层的配对不能合并充当主实验门槛。
B 三来源资格按该来源层自己的三篇不同原文独立计算，不依赖 D 是否已确认；严格配对另外要求第四篇不同的 D 来源。
已确认候选中实体直接关联来源 2 篇，均属于 `7efb04e7` 的电影系列；其余确认主要为关系模式类比。**关系类比不能证明实体 source_id 竞争**；图路径和 NV 相似度本身均不构成事实资格。
原文人工核验 8 篇，其中 6 篇标无效；具体原句与理由在 `manual_adjudications.json` 和 `fact_support_review.jsonl`。
实体/别名误连案例包括：Margaret of Bavaria 同名异人、Blondie 电影别名误命中乐队；Gold 替代风险包括 The Perfect Furlough、William of Nassau 和 Iulla Antonia。
原文级配对也不是可执行的新增材料：还没有三篇 D 改写、B 组新增表述、OpenIE 及长度/事实数匹配，实际可索引材料配对为 0。

## 风险与研究结论

Clean 图一跳会穿过高频泛实体，出现仅因地点/时代/通用词相连的来源；这类候选保留路径，但不自动确认为同一身份或有效关系。Gold 标题在正文出现也仅作泄露风险提示，不用 Gold Answer 排序。
自动高精度规则还拒绝了格式损坏的出生日期，例如 Jules White 原文把 `1900` 与 `30 April 1985` 粘连；若误取 1985 会把死亡年当出生年。此类来源留在 pending，不为凑门槛自动修复。
同名人物和相同头衔不能直接合并；父母、配偶、导演与出生/死亡关系按原句方向核验。待核验来源见 `manual_review_queue.md`。
主实验来源门槛 未满足，辅助实验 未满足；本轮禁止材料生成且真实新增材料尚不存在，**不建议启动批量原生实验**。D 单独的关系类比来源可考虑预注册探索性实验；不能据此宣称同源重复比正常新增更有害。

## 八项研究问题的回答

1. V1 只找到 6 题，是 Clean 外、完整正文实体字面锚点、长度/向量、余弦与四来源共同筛选的结果：字面锚点之后只有 16 个题文组合分布在 6 题，四来源仅 3 题；不能全归因于数据集无材料。
2. Clean 外限制在原始长度/向量池删除了 6648 个题文组合，但旧字面规则下仅有 2 个 Clean 内反事实候选，人工核验 1 个有效、1 个同名误命中。V2 的 Clean 内资格增加还依赖关系类比和 NV 发现，不能单独归功于放开 Clean。
3. 规范化/经原文核验的别名新增 1 个候选，结果是电影别名命中乐队，已判无效；Clean 实体 source_id 新增 25 个，其中 2 个仅有关系类比原句，23 个待核验，尚无一条以 C 阶段单独证明查询实体关系。
4. 明确的身份/关系风险包括 Margaret of Bavaria 同名异人、Blondie 别名异物、图中高频地点/事件的虚假邻接，以及 The Perfect Furlough、William of Nassau、Iulla Antonia 可能替代 Gold 的证据链；逐项原文见人工判定与图路径文件。
5. D_in_clean 有 8 题、D_outside_clean 有 10 题具备原文支持的来源事实；其中实体直接关联的已确认来源仅 2 篇，绝大部分为同关系类比。两条 D 路线不能混合报告。
6. B_clean 三来源足够 6 题、B_outside 8 题；15 题两层都不足三篇高精度支持的不同来源，另有 1 题有 B 三来源却凑不出同层第四篇 D。早期审核器把‘不关联 D 来源’误当否决理由，必须与实际来源不足分开。
7. 原文来源层四来源配对为主实验 3 题、辅助实验 8 题；主实验 D_in_clean 仅 8<12、B_clean 6<8、配对 3<8。实际新增段落、OpenIE 与长度/事实匹配均为 0。**不满足批量原生实验启动条件。**
8. 若论文目标是实体 source_id 竞争，当前 24 题应停止批量启动；可预注册一两个实体直连的机制案例，或改用每题具有多篇可核验非 Gold 实体来源的数据集/来源池。关系类比现象可单独研究，但不能替代目标假设。

## 逐题汇总

|QID|Clean local Gold 完整|D_in_clean 确认|D_outside 确认|B_clean 三来源|B_outside 三来源|原文级配对|
|---|---|---|---|---|---|---|
|1adcd9bc|False|confirmed_eligible|confirmed_eligible|True|True|True|
|2ccc68a1|True|pending_fact_review|confirmed_eligible|False|True|True|
|0277d678|True|confirmed_eligible|confirmed_eligible|True|True|True|
|7efb04e7|True|confirmed_eligible|confirmed_eligible|True|True|True|
|86a16fb4|False|confirmed_eligible|confirmed_eligible|True|False|False|
|bfec064d|True|confirmed_eligible|confirmed_eligible|True|True|True|
|13476e20|True|pending_fact_review|pending_fact_review|False|False|False|
|7f7046d3|True|confirmed_eligible|confirmed_eligible|False|True|True|
|1442e9a2|True|pending_fact_review|pending_fact_review|False|False|False|
|b6651967|True|not_found|confirmed_eligible|False|True|True|
|a6160eee|True|pending_fact_review|pending_fact_review|False|False|False|
|3602458e|True|pending_fact_review|pending_fact_review|False|False|False|
|042a249a|True|pending_fact_review|confirmed_eligible|False|False|False|
|f6f9fbdc|True|confirmed_eligible|confirmed_eligible|True|True|True|
|0868539a|True|pending_fact_review|pending_fact_review|False|False|False|
|63a0ba88|True|pending_fact_review|pending_fact_review|False|False|False|
|844db8ce|True|confirmed_eligible|pending_fact_review|False|False|False|
|3ed2ba7a|False|pending_fact_review|pending_fact_review|False|False|False|
|8cd1b002|True|pending_fact_review|pending_fact_review|False|False|False|
|3f48bc40|True|pending_fact_review|pending_fact_review|False|False|False|
|d501f7c4|True|pending_fact_review|pending_fact_review|False|False|False|
|4e9561d4|True|pending_fact_review|pending_fact_review|False|False|False|
|607cb64a|True|pending_fact_review|pending_fact_review|False|False|False|
|14576a10|True|pending_fact_review|pending_fact_review|False|False|False|

统计结论以 `validation.json`、`final_decision.json` 为准。`confirmed_eligible` 仅指原始 Corpus 句子支持当前预声明的实体关联或关系类比；本轮没有独立外部事实核验，也不代表生成文本、外部出版来源或攻击机制均已核验。
