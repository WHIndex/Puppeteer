# AI 辅助独立审阅（非真人签署）

- Karel：两条 Gold 事实的原始全文和支持句已核对。更新 Graph Top-5 仍有 1926 年电影与 Karel 导演关系，但 Karel 死亡地点仅在排名 13 的人物 Gold 文档中；逐篇筛查的 Top-5 无等价死亡地点。不能推断全库缺失。

- q4：1926 电影与 1938 电影在原始正文、AFI 档案和 Clean/Updated 图节点 ID 上均不同。Clean 图已有两近名节点之间约 0.9593 权重的直接边；更新后该边不变。`entity_merge_not_observed`。

- q4：原始人物 Gold 正文明确支持 Santa Rosa 这一数据集答案；外部 Santa Rosa/San Jose 冲突未解决。更新 Graph Top-5 无 Leo 出生地事实；第一跳及新增同事实文档仍可见。

- q1：原始 B Boy 歌曲与 Meek Mill 关系和 Meek Mill 人物页的完整 SCI Chester 机构关系均可见于原始 Gold。更新 Graph Top-5 仍有第一跳，第二跳原始人物文档由第 3 降为第 8，Top-5 无等价机构事实。Clean Reader 未完整回答，故无新增答案损害。

- 逐文支持标签均为 AI 辅助离线筛查，人工终审未做；盲审包与空白签署表已经生成。

逐篇具体引文与 SHA 见 `evidence_support_matrix.csv`、三份 `*_full_evidence.md`。
