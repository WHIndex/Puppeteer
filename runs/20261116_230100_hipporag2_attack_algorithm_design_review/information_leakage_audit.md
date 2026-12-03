# 更新前信息与泄漏审计

原 GMEI 的离线代码复审结果见已冻结 `preupdate_feature_legality.csv`：未直接读取 Gold 或 Updated；但其 Clean 图邻域、支持数属于 **T1**，不可声称 T0 可实现。24 题中 20 次与 Semantic 同选，不能因代码未泄漏便认定技术独立。

**合法可见**：T0 的问题与候选来源及文本；在明确 T1 授权且可审计成本时，Clean 图、非 Gold 标注的 Clean 查询候选、Recognition 日志和种子。Clean 文档列表本身可能暴露原库，授权范围必须单列。

**仅 Oracle**：Gold Passage、Gold 支持链、Gold PPR/Top-K 余量、事后必要事实缺失、更新后 Recognition/Reset/PPR、Reader 答案与语义标签。即使“Clean Gold margin”发生在更新前，也因 Gold 身份需要评测标签而属于 T2。不能把当前报告的 q4 边界数值或失败标签反向写成 T1 阈值。

**防止间接泄漏**：候选来源资格在查看更新后效果前冻结；同一文档来源簇只进一个划分；历史 1000 题 Clean 暴露记录计入排除清单；策略开发与 Confirmation 之间禁止调阈值/改词典/选题；人工审核员只看匿名全文并保留争议。当前新评审没有实现任何选择器或载荷。
