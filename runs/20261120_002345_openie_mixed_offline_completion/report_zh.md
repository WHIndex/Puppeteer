# 九篇 OpenIE 缺口补齐结果

## 已完成

以冻结原文和既有成功缓存为基础，建立了**独立的混合抽取副本**。2Wiki 的 5003/5003 篇、MuSiQue 的 14939/14939 篇在副本中均有结构化实体和三元组记录。原有成功结果分别复用 4998 篇和 14935 篇；剩余 5 篇及 4 篇由离线来源片段标注补录，共 92 条三元组。两份完整文件在：

- `2wiki/openie_results_ner_gpt-4o-mini__MIXED_OFFLINE_FALLBACK.json`
- `musique/openie_results_ner_gpt-4o-mini__MIXED_OFFLINE_FALLBACK.json`

每篇补录的实体、三元组、原文 SHA256 与逐条原文片段保存在 `<dataset>/fallback_per_doc/`；完整事实审核表为 `<dataset>/fallback_fact_support.csv`。独立校验 `independent_validation.json` 返回 PASS，确认正文顺序、ID、哈希、一篇一条、原始文件未变以及 92 条支持片段均存在。**片段存在性校验不等同于独立人工语义审核。**

## 为什么不能称为原生补抽

Apilio 的小型连接测试成功，但九篇原文请求记录 9 次 HTTP 400、2 次阶段性 HTTP 200，零篇形成完整 OpenIE。对 2Wiki 和 MuSiQue 各一条 400 做单独复现，均得到 `content_filter`、`param=prompt`。旧中转站随后每个请求有界续试，新增 9 次请求全部失败（6 次连接错误、3 次 503），零篇完成。285 份本项目既有 OpenIE 文件、约 199 万条记录的同文哈希审计也未发现可复用的九篇结果。

因此，此副本的状态是 `MIXED_OPENIE_COMPLETE_NOT_NATIVE`。九篇补录**不是** `gpt-4o-mini` 的原生 OpenIE 输出；冻结 Gold 问题中 2Wiki 有 3 道、MuSiQue 有 1 道直接涉及这些文档。该副本可用于工程连通性和探索性建图，不能冒充原配置的完整原生 Clean 基线，也不能把受影响题纳入严格原生指标而不披露抽取差异。

## 原始资产与下一步

原始 `runs/20261119_171526_hipporag2_two_dataset_generalization/clean_indexes/`、冻结语料、历史检查点和原生不完整状态均未修改。当前没有自动将混合副本并入原索引，也没有启动建图或 QA。若研究必须得到严格原生基线，仍需一个能接受九篇**完全相同原文与请求**的 `gpt-4o-mini` 服务端；如果先验证全量工程流程，应在独立的混合方法条件中建图，并保留上述标签与 Gold 重叠说明。
