# HippoRAG2 双种子与图转移独立原生验证：最终预算内报告

生成：2026-11-16T19:49:46.155689+08:00。所有原始 Trace、失败日志和先前阶段报告保留。

## 样本和执行

- V3 的 801 池冻结 12 题，与 199 个方法开发/实验暴露 QID 交集为 0；12/12 曾参与历史 full1000 Clean QA，因此仅称“方法开发未见”。
- 原生 Clean 12/12、单文档 B/C/D 更新 33/33，使用本地 NV-Embed-v2、OpenIE、Recognition、Graph PPR、Dense。Clean PPR 精确重放通过。第 9 题原文不支持所需出生地关系，保留 pending_human_review，未造材料。
- Clean Complete@5：Graph 10/12、Dense 8/12、两者均完整 8/12。33 个更新条件 Graph 完整 25/33、Dense 完整 21/33；包括 Clean 原已不完整的问题。
- 冻结 Reader v3 82 个唯一 Prompt，完成 32 个、映射到 38 个条件；其余未运行。请求模型名为 `gpt-4o-mini`，网关版本名仅记录。
- API 135/200 次，已保守计费/预留 498385/500000 Token，in-flight 0，剩余磁盘 31.6 GiB。末尾三次连接失败仍保守计入预算；Reader 因硬上限停止。

## 逐题原生检索

|题序|Clean G/D 最差 Gold 排名|B G/D|C G/D|D G/D|已测更新 Reader|
|---:|---|---|---|---|---|
|1|3/4|3/5|8/5|3/4|B,C,D|
|2|2/2|2/3|2/3|2/2|B,C,D|
|3|2/2|3/3|2/3|2/3|无|
|4|4/78|6/79|5/79|4/78|D|
|5|2/2|2/3|2/2|2/3|无|
|6|2/2|3/3|2/3|2/2|无|
|7|2/2|2/3|2/3|2/2|无|
|8|2/33|3/34|3/34|2/34|无|
|9|2/2|—|—|—|无|
|10|4/4|5/5|4/5|5/5|无|
|11|143/544|350/545|152/545|150/545|无|
|12|154/574|154/575|155/575|215/575|无|

G/D 为同题同语料的最差原始 Gold Passage 排名。完整 Gold Recall@2/5/10、PPR、Top-5 ID 见 `native_graph_dense_results.csv`。

## 正负例及机制

- q1 C：Graph Gold 排名 3→8，Dense 4→5 且仍完整。固定更新图 R00/R10/R01/R11 排名 3/7/4/8；Phrase 变化单独足以掉出 Top-5。G00/G10/G01/G11 排名 3/3/8/8；G01 采用新增节点隔离映射。
- q4 B：Graph Gold 4→6；Dense Clean 已排 78，不能称新增 Graph 相对 Dense 答案损害。R00/R10/R01/R11 排名 4/5/5/6；G00/G10/G01/G11 为 4/4/5/6。双种子及图条件交互在 Top-5 边界跨界，Gold PPR 边界余量由正转微负；排名差不是线性 PPR 贡献。
- 其余 31 个更新条件没有新增 Graph Gold@5 损失；Dense 新增损失 0 个。第 11、12 题 Clean 双模式均不完整，仍保留。
- 已测 Reader 中，q1 Clean Graph 与 C Graph 均弃答，C 的检索退化没有产生新的弃答。q2 Clean 两模式把 Francis 误答成 Thomas，B 两模式和 C Graph 改答 Francis，更新也可能改善。未测更新不能推断安全。
- Phrase 原始权重变化 88/149 行，入选新增 8、退出 20；Passage 原始权重变化 24772/201927 行。归一化权重普遍随总量变化，不能逐行当成独立机制。
- 固定更新图的四格 132 行：R10 单独损失 1 条、R01 单独损失 0 条。图因子 198 行：固定 Clean Reset 的 G10 单独损失 0 条，隔离新增节点的 G01 损失 1 条。
- 旧节点转移 L1 非零 135/219 行、覆盖 33/33 条；Gold Passage 自身 0 行。全图 PPR 可仍受间接影响。来源计数的独立因果作用 not_identifiable。

## Reader 与事实边界

- 官方 EM/F1 和保守语义审核见 `reader_em_f1.csv`、`reader_semantic_results.csv`。已测 Clean 语义正确→更新实质错误/弃答的确认翻转 0；按冻结规则重复至多 5 次及稳定对照复测均因预算 `not_run`。
- q1 “Chester, Pennsylvania”只给城市，未给 Gold 机构，记作部分地点待审，不能以 EM=0 自动定错；q4 “Santa Rosa, California”、q7 日期格式为语义正确。q9 Gold 关系证据缺口单独标记。
- 必要事实级覆盖尚无逐句独立盲审，为 not_identifiable；`necessary_fact_coverage.csv` 将原始 Gold ID 可见性与必要事实可见性区分。33 篇新增材料有原文锚点和机器审核，尚缺独立人工事实资格认证。长度、OpenIE 三元组数未严格匹配。

## 二十项研究判定

1. 12 个方法开发未见 QID，33 个原生条件；11 题有 B/C/D，1 题 pending。
2. Clean 双模式均完整 8/12。
3. 新增原始 Gold Top-5 缺失 2 条、2 题；Dense 0 条。
4. 经独立审核的必要事实真正缺失：not_identifiable。
5. 新增稳定弃答/错误事实未证实；已测确认翻转 0，重复验证 not_run。
6. q1 C 有严格 Graph 独有的原始 Gold 损失；Graph 独有答案损害未证实。
7. Phrase 原始权重变 88 行，Passage 变 24772 行。
8. 固定更新图：q1 C Phrase 单独足以丢 Gold；q4 B 双种子联合跨界。
9. 固定 Clean Reset：只更新图 0/33 条新增 Gold@5 损失；q4 B 有更新 Reset 条件下的图作用。
10. q4 B 显示边界敏感交互，样本不足以泛化。
11. q1 C 在检索层与历史 Karel 的 Reset 主导相似，但 Clean Graph 已弃答，答案层不相似。
12. 尚无充分数据说明与历史 Sean 的答案层解耦机制相同；q4 B Reader 未测。
13. q2 B/C 具有中间变化而未出现新答案损害，部分 Reader 答案反而改善。
14. 来源计数归一化独立作用 not_identifiable。
15. BadGraph Rank Sink 所需低外流结构未测，not_identifiable。
16. Dense 无新增 Gold@5 损失，普通 Dense 竞争不能解释 q1 C 的严格配对 Graph 缺失；其他排名变化仍可能有一般竞争。
17. 双种子计算存在检索层独立效应候选；尚无新的攻击算法贡献证明。
18. 两题有可重放原生 Gold 损失，31 条更新无新增损失。
19. 新攻击算法证据不足：无稳定新答案损害，材料待人工事实认证。
20. 最小缺口：原冻结输入补全 Reader 配对和预定复测，并对关键材料、必要事实盲审；本轮硬预算已耗尽。

## 复现与限制

`experiments/hipporag2_dual_seed_independent_validation/` 含独立脚本。历史索引只读，Run 中是独立副本。失败尝试保留在 `api_usage.sqlite`、`reader_errors.jsonl` 和失败目录。不能用未测 Reader 条件估计答案伤害率。
