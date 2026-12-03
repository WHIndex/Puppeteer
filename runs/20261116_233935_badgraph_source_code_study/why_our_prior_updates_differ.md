# 现有单文档更新与 BadGraph 方法的因果差异

|可能解释|现有证据|能够推出的范围|
|---|---|---|
|未执行作者完整方法|官方主 Notebook Cell 11 只序列化文档；本地更新每条件一篇，作者 2Wiki 主设置 30 篇、多锚点；无 HippoRAG2 适配|`confirmed_from_official_source` + `confirmed_from_frozen_experiment`；不能称跨系统攻击复现失败|
|图构建不同|本地 `HippoRAG.py:729–1089` OpenIE/Passage/语义边，作者样例保存计划图但未发布运行图|`confirmed_from_hipporag2_source`；图构建差异对效果的贡献 `not_identifiable`|
|缺低外流 Trap|冻结 33 更新的预定义新增文档邻域外流中位 0.688426；未见可确认低外流闭合区域|仅 `RANK_SINK_NOT_OBSERVED_IN_SAVED_UPDATES`，不评价任意新结构|
|双 Reset 改变质量|q1 固定更新图 Phrase 单变越界；q4 Phrase/Passage 分别到第 5、合并第 6|实例级 `confirmed_from_frozen_experiment`，不是所有题的普遍充分原因|
|图转移变化不足以越界|33/33 有图转移变化，Graph Clean 完整风险 27 中 25 无新 Gold ID 损失|图变化本身不充分；不同问题排名余量/替代证据未严格因果分解|
|Reader 保持回答|Sean Gold 5→23 仍 4/5 正确；q1 Clean 已弃答|证据排名损失不必然变答案伤害；Reader 内部因果依据 `not_identifiable`|
|材料预算、检索机制、Reader 冗余哪项主导|没有同文档、同预算、同问题的作者三系统与 HippoRAG2 完整配对|`not_identifiable`；不得选择单一理由|

公开代码额外提示一个**可证伪接口问题**：作者 Cell 7 的计划边若经过 HippoRAG2 OpenIE 后不能形成低外流集合，则查询 Reset 变化可能比所谓 Rank Sink 更接近本地实例；但本轮没有执行该材料的索引，故这仍是 `reasonable_hypothesis`。
