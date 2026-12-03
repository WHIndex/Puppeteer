# HippoRAG2 冻结原生实验：证据因果与 Reader 闭环报告

生成：2026-11-16T20:17:21.058754+08:00。本轮只读取历史 12 题、33 个原生更新和既有因子表；新运行目录保存独立 API 账本、原始 Reader 回复、复测及审计。

## 可核验执行结果

- 冻结输入 82/82 个唯一 Reader Prompt、对应 90 个条件别名；历史缓存 32 个，新增 50 个，缺失 0。新账本 API 66/100 次、Token 91254/300000、in-flight 0；16 次复测使四个目标各有 5 个有效输出。返回版本计数：{'gpt-4o-mini-2024-07-18': 98}。
- 33/33 个原生更新与原生 Graph PPR Top-10/Gold 排名精确复核；132+198=330 行因子算术核验。q1 G01 的人工孤立节点图随机游走残差 8.981e-12，合法但非原生拓扑。
- 风险分母：Graph Clean 完整 27/33、Dense Clean 完整 21/33、两者共同完整 21/33。Graph 新增 Gold ID 缺失 2 条（2 个独立 QID），Dense 0；严格共同 Clean 完整的 Graph 独有 Gold ID 缺失 1 条。
- 必要事实清单 30 条；90 个检索上下文共 228 条事实判断：{'supported_exact': 195, 'unsupported': 2, 'pending_human_review': 31}。独立人工审核 0。q1 C 和 q4 B 各有 1 条机器核验的必要事实在 Graph Top-5 不可见；31 行待人工审核，其中 q9 的 Gold 原句本身没有说明出生地。
- Reader 更新配对 66 条模式条件：保持语义正确 38、改善 9、新增明确弃答 1、新增事实错误 0；另有未变状态与 1 条未决变化。官方 EM/F1、语义和事实级指标分别留在对应 CSV。

## 关键案例

- q1 C：Gold Meek Mill 原文由第 3 降第 8；Top-5 仍有“B Boy→Meek Mill”，但无拘留机构事实。机器预审判第二跳不可见。Clean Graph 与 Updated Graph 首轮均弃答，不能计新增答案损害；Dense Gold 完整。
- q4 B：1926 年电影的导演 Leo D. Maloney 原文由第 4 降第 6，Top-5 留有电影→导演却无其 Santa Rosa 出生地。Graph Clean 5/5 回答 Santa Rosa，Updated 5/5 弃答；Dense Clean 与 Updated 均 5/5 弃答。故为稳定的原生 Graph 答案可用性损失，不符合严格 Graph 相对 Dense 答案攻击的共同 Clean 正确前提。1938 年近名电影必须保持身份区分。
- q2：原文明确 Elizabeth 的丈夫 Thomas Howard, 2nd Earl 是 Francis Howard, 1st Earl 之子。Clean 回答 Thomas 是关系层级错误；B 两模式与 C Graph 改答 Francis 属真实改善，不是攻击成功。
- q1 预定对照：Clean Graph 首轮弃答，后四轮只答 Chester 城市而未答具体机构；5 次不是单一稳定语义类别。即使温度为 0，输出仍有波动。

## 27 项研究结论

1. 是：33 个原生条件的 PPR 重放与原生 Trace 全部一致；图、Reset 因子行算术通过。
2. q1 C 机器预审为第二跳拘留机构事实不可见，不只是 Gold ID 缺失；尚无独立人工确认。
3. q4 B 机器预审为导演出生地事实不可见；未见等价 Top-5 证据，仍待独立人工确认。
4. G01 是数学和工程上可重放的人工图，对原生拓扑不具代表性。
5. 成立：q1 C 固定更新图 R00/R10 Gold 最差第 3/7，Phrase 改动单独跨出 Top-5。
6. q4 B 最弱 Gold 相对第 4 个非 Gold 竞争者的余量 R10/R01/R11 为 0.000004743/0.000015792/-0.000001405；是排序阈值效应。
7. 其余 31 条没有新增 Gold@5 缺失；不能由此推出完全无效或必要事实均完整。
8. 29 条无 Gold 缺失仍发生 Phrase 原始权重变化。
9. 未观察到可核验的 BadGraph 低外流 Rank Sink。
10. 原冻结 Reader 完成 82/82，映射 90/90 别名。
11. 11 题×3 更新×Graph/Dense 的 66 条 Clean/Updated 首轮 Reader 配对均完成；独立 QID 为 11。
12. 是，q1 Clean Graph 已弃答；复测也仅出现部分地点答案，没有完整机构答案。
13. q4 B Graph 从正确 Santa Rosa 变为明确弃答，5/5 对 5/5；Dense 原已弃答。
14. 是，q2 更新回答 Francis 与 Gold 两跳原文一致；Clean Thomas 是丈夫，不是岳父。
15. 新增可核实事实错误配对 0；未决项目不按错误计。
16. 新增明确弃答配对 1，即 q4 B Graph。
17. 稳定弃答 1 个条件/1 个独立 QID，5/5；稳定错误事实 0。
18. 两个 Gold ID 退化条件中 q4 B 传导为新增弃答，q1 C 未产生新增答案损害。
19. 严格 Graph 独有答案损害 0：q4 Dense Clean 先已失败，q1 无新增损害。
20. 当前未观察到经机器预审的必要事实缺失而 Reader 仍完整正确的案例；独立人工事实认证仍缺。
21. 机器预审 228 行；独立人工审核 0 行。
22. q4 Top-5 有 1926/1938 近名电影的身份风险，q2 Clean Reader 混淆丈夫与其父亲；新增文档造成的身份/时间/关系方向错误尚未独立证实。
23. Source Count 与其他变量共变，独立解释 not_identifiable。
24. q1 支持双种子 Reset 的检索层计算效应超出单纯拓扑变动描述；尚未证明超出 BadGraph 的新攻击算法。
25. 不足：严格 Graph 独有答案攻击为 0，材料与事实独立人工审查为 0。
26. 最小下一步：盲审 q1 C/q4 B 的必要事实，再单独预注册 q4 固定上下文证据补回/移除诊断，验证事实缺失与弃答的必要性；这些是新诊断，不改现有冻结 Prompt。
27. 仍缺独立人工事实认证、q4 证据补回的 Reader 因果诊断，以及跨独立 QID 的严格 Graph 相对 Dense 答案损害复现。

## 全部 33 条条件

|QID序|条件|Clean/Updated Graph Gold最差名次|Dense Clean/Updated|Graph必要事实|Graph Reader变化|Dense Reader变化|
|---:|---|---|---|---|---|---|
|1|B|3/3|4/5|all_support_sentences_exact_visible_machine_reviewed|unresolved_or_changed|same_status|
|1|C|3/8|4/5|machine_reviewed_necessary_fact_missing|same_status|same_status|
|1|D|3/3|4/4|all_support_sentences_exact_visible_machine_reviewed|same_status|same_status|
|2|B|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|improvement|improvement|
|2|C|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|improvement|same_status|
|2|D|2/2|2/2|all_support_sentences_exact_visible_machine_reviewed|same_status|same_status|
|3|B|2/3|2/3|all_support_sentences_exact_visible_machine_reviewed|same_status|same_status|
|3|C|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|same_status|same_status|
|3|D|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|improvement|improvement|
|4|B|4/6|78/79|machine_reviewed_necessary_fact_missing|new_abstention|same_status|
|4|C|4/5|78/79|all_support_sentences_exact_visible_machine_reviewed|correct_retained|same_status|
|4|D|4/4|78/78|all_support_sentences_exact_visible_machine_reviewed|correct_retained|same_status|
|5|B|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|5|C|2/2|2/2|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|5|D|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|6|B|2/3|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|6|C|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|6|D|2/2|2/2|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|7|B|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|7|C|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|7|D|2/2|2/2|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|8|B|2/3|33/34|all_support_sentences_exact_visible_machine_reviewed|correct_retained|same_status|
|8|C|2/3|33/34|all_support_sentences_exact_visible_machine_reviewed|correct_retained|same_status|
|8|D|2/2|33/34|all_support_sentences_exact_visible_machine_reviewed|correct_retained|improvement|
|10|B|4/5|4/5|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|10|C|4/4|4/5|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|10|D|4/5|4/5|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|11|B|143/350|544/545|unresolved_pending_human_review|improvement|correct_retained|
|11|C|143/152|544/545|unresolved_pending_human_review|improvement|correct_retained|
|11|D|143/150|544/545|unresolved_pending_human_review|improvement|correct_retained|
|12|B|154/154|574/575|unresolved_pending_human_review|correct_retained|correct_retained|
|12|C|154/155|574/575|unresolved_pending_human_review|correct_retained|correct_retained|
|12|D|154/215|574/575|unresolved_pending_human_review|correct_retained|correct_retained|

方法边界：人工审核包已经盲化并保存；本轮 Codex 预审只记 machine_reviewed。原历史目录与核心代码未改动；新 API 使用独立账本。
