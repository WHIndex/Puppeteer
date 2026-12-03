# 源码学习后的研究问题与证据等级

|命题|等级|依据与可证伪要求|
|---|---|---|
|作者公开 Notebook 对 HippoRAG2 有可直接运行的适配|`not_implemented`|Cell 1:63–69 只接受三系统；无 HippoRAG2 索引/查询接口|
|作者论文只把 HippoRAG2 列入概率流范式，而未报告原生效果|`confirmed_from_official_source`|论文 Table 1 与实验 §6；USENIX 三系统说明|
|公开工件能离线校验固定样例预测指标|`confirmed_from_official_source`|`offline_qa_validate.ipynb` Cell 4/6；历史复算输出|
|公开工件可图级重放 FastGraphRAG Rank Sink|`not_released`|无攻击后运行图、Reset、PPR；`attack_graph` 为加权计划/中间表示|
|HippoRAG2 的 Recognition 改变事实准入，双 Reset 与边权改变 PPR 排名|`confirmed_from_hipporag2_source`|`rerank.py:17–147`; `HippoRAG.py:1407–1610`|
|固定更新图的 Phrase 变化可独立导致 q1 检索损失|`confirmed_from_frozen_experiment`|R00=3、R10=7；仅该实例|
|把作者结构文档经 HippoRAG2 OpenIE 后可形成相同低外流 Trap|`not_tested`|需未来独立、预算匹配、预注册的原生建图；不可按意图边推断|
|双 Reset 能系统性缓冲或放大结构图扰动|`reasonable_hypothesis`|需未见 QID 上固定图/固定 Reset 配对，比较连续 PPR 与 Gold 覆盖；不以测试 Gold 选材料|
|已有 Candidate A 比 Semantic/BadGraph 有独立攻击优势|`not_identifiable`|严格 Graph 独有新增答案损害 0，尚无 Gold 盲前置决策规则或独立确认|

优先补的不是新攻击载荷，而是**已冻结材料的接口证据**：为一个预注册样本逐层核验计划文本→OpenIE 实体/关系→实际边与权重→Recognition→Phrase/Passage Reset→真实转移外流→Top-K/Reader；现有官方包缺中段，未来若实施须另立授权、预算与对照。当前适合作为系统机制研究，不足以提出新通用数学机制或新攻击算法。
