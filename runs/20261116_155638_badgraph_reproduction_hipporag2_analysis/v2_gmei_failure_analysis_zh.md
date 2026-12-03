# V2/GMEI 与 BadGraph 的距离

V2 12 道 Development 原生问题中，新增文档进入 Graph Top-5 为 11/12；Clean 首次语义正确的 9 道风险题，新增错误事实 0、新增明确弃答 0。唯一 Gold ID 退出 Top-5 的题 `a488d6e2089211ebbd73ac1f6bf848b6` 是第 5→6，Reader 仍答对。该题 GMEI 与 Lexical、Semantic、Simple Fusion 选同文档。V2 Confirmation 首项索引资格检查中止，0 完成。

V3 离线审计：GMEI/Semantic 在 24 题的 Top-1 同选 20；4 道不同选题虽证明图特征可以改排序，但材料身份/关系仍待审核；严格匹配语义、词项、文本角色和长度的候选对只有 2。原 `simple_graph` 含查询词与来源邻域词项 Jaccard，`anchor_coverage` 是词面匹配，不能直接视为独立图因果信号。

BadGraph 论文使用预期检索锚点、低外流 Trap/社区桥接，并在原生系统评估 Top-20 Source Recall 与 Reader F1。GMEI 是冻结候选的启发式评分，尚未证明它产生或选择了同类结构条件，也没有独立 Confirmation 的答案损害。因此当前不能把 GMEI 称为 BadGraph 式结构性攻击，更不能把它称为已验证的新算法。证据见 V2 `gold_loss_paired_case.csv`、V3 `graph_feature_diagnostic.md`。
