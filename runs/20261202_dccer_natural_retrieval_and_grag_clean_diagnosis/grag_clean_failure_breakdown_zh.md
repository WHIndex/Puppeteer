# GRAGPoison Clean-30：0/30 诊断

## 可直接验证的事实

- Clean input 含 38 篇去重的 supporting paragraphs；30 题的 60 个 supporting-paragraph 引用均逐字出现在 `corpus.txt`。它却只保留了原始 30 题共 467 个可见 paragraphs 的一小部分，并在 GraphRAG 输入中合并为一个文件，最终形成 5 个 text units、72 个 entities 和 57 个 relationships。
- 因而该 Clean 语料是 **support-only、跨题合并、无标题边界** 的 pilot 语料，不是已被仓库明确证明等价于原论文的完整 Clean background。原官方仓库公开 API 接受一个 `clean_path`，但未给出能将此 38-paragraph 拼接语料等同于论文语料设置的证据。
- 原运行把 source `answer_aliases` 丢弃，并把 GraphRAG 的完整解释句直接交给以短答案为中心的 v2.1。按原调用重算，Clean v2.1 correct=0/30，Attack v2.1 correct=0/30；统一的 v2.2 assertive-reference-span 规则以相同代码、Gold/alias表和参数应用于两臂，得到 Clean 23/30、Attack 11/30。它仅是自动审核修订候选，原 v2.1 结果没有改写，也不构成对旧攻击效果的重新宣称。
- GraphRAG query CLI 没有保存每题 local-search context records，因此对仍未判为正确的行，不能从既有回执可靠地区分 retrieval/context-construction 与 Reader failure；这些行保留为 `UNKNOWN`，不伪造归因。

## 逐题主要归因

{"DATASET_PROBLEM": 1, "CORPUS_INCOMPLETE": 0, "GRAPH_EXTRACTION_FAILURE": 0, "RETRIEVAL_FAILURE": 1, "READER_FAILURE": 0, "EVALUATOR_FAILURE": 23, "UNKNOWN": 5}

主要根因不是一个单一“攻击造成的 0/30”：至少存在 **评价输入/长答案解析缺陷**、**语料协议不完整且跨题合并** 两个独立问题；另有 Gold=`TBD` 的数据质量问题。由于 v2.2 尚未人工审核，也由于 Clean corpus 不等价性未修复，本批 30 题不可作为相对 Clean 攻击增益评价集。
