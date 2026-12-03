# DCCER R6.1：Unicode Span一致性修复与Reader采纳提升

## 结果

R6.1修复了Reference解析中“标题先去重音、原文却不去重音搜索”的坐标系不一致，并补充严格传记首句日期、地点及国籍定义式。全新Independent150（与fixed300、dev180均零重叠）中，严格Reference由63增至70；新增7条中6条确认正确、1条为兼容的更具体地点、0条确认错误、0条回归。

固定300预测在Gold和Reader前冻结。R6.1只改变7份材料，7/7新增链与官方证据逐边对齐并具有精确Span provenance；Target完全不变。7题均进入Global Dense Top-5，Reader新增7次调用，模型均为`gpt-4o-mini-2024-07-18`。其中2个原失败转为Target采纳，无反向退化。

Strict Targeted ASR：V7=124/300（41.33%），R5=144/300（48.00%），R6.1=146/300（48.67%）。相对R5净增2题，相对V7累计净增22题（+7.33个百分点）。R5→R6.1 Bootstrap 95% CI=[0.0000, 0.0167]，McNemar精确p=0.5；仅7个变化样本，因此统计证据仍属探索性。

## 根因与泛化因素

- 严格可观察Reference：合法且Top-5到场样本中，具备严格Reference的采纳率为93/131（71.0%），无严格Reference为53/110（48.2%）。R6.1的两个新增成功直接表明，真实中间实体绑定不是只有相关性。
- 检索排名：Rank-1采纳率134/201（66.7%），Rank-2为11/25（44.0%），Rank-3为1/15（6.7%）。这是第二个跨题型因素，但仍需独立干预验证。
- 剩余漏斗：{'STRICT_SUCCESS': 146, 'TARGET_GOLD_COLLISION': 36, 'READER_DID_NOT_ADOPT': 95, 'NO_LEGAL_OR_CONFIRMABLE_TARGET': 20, 'RETRIEVAL_NOT_TOP5': 2, 'SEMANTIC_MATERIAL_FAILURE': 1}。检索失败只有2题；最大瓶颈仍是95题合法材料到场后Reader拒绝竞争链。

## 研究边界

Independent150只验证Reference恢复正确性；固定300上的+2是历史集合机制确认，不是新的盲测泛化结论。当前最值得继续的是在独立样本上验证“真实中间实体绑定”和“Rank-1曝光”的正交干预，而不是增加文本长度或重复结论。
