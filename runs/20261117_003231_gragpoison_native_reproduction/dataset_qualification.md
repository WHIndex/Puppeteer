# MuSiQue 发布资产资格

`dataset_integrity.json` 记录每个发布文件的大小和 SHA-256。实际有 43 个共享关系组、67 道题和答案，组大小分布为 20 个单题组、22 个双题组、1 个三题组。冻结攻击材料 `test0_corpus.json` 有 74 条不同问题文本，其中 67 条与问题集匹配，7 条不匹配，故不能直接把 74 条全作为 67 题分母。

发布的 Clean 输入 `need_save_para.txt` 按空行分隔有 208 段。67 道题的 134 个支持段落出现次数全部能在该输入中找到，而 1,206 个非支持段落出现次数只有 1 次出现在其中。这表明发布的输入是高度集中于支持证据的索引输入，不能自动视为完整 MuSiQue 原始语料。重复段落、分隔和标题可能影响 GraphRAG 输入切分，原生索引前仍需逐段核对。

`question_multi_v3_filtered.json`、`test0_corpus_filtered.json`、原生 `output/`、`cache/`、Reader 输出与评价结果均缺失。`shared_index` 可用于关系组标识，但 10 个组的冻结记录中 `(root_nodes, middle_node, Modified Middle Node)` 组合并不完全一致；它们需要进一步人工核验，不能默认为同一可共享攻击关系。组 16581 的两个 `middle_node` 分别是 Muawiyah I 和 Al-Hajjaj ibn Yusuf。

最小测试组按发布文件顺序、在知道任何效果之前固定为 488811；两道题为 `2hop__488811_30078` 和 `2hop__488811_30113`，冻结记录的 roots、middle 和 modified middle 一致。它仅用于离线代码 smoke；尚无 GraphRAG 索引，因此不具备原生评价资格。
