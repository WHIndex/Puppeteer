# 冻结材料兼容性

以 `group_eligibility_review.csv` 和 `relation_grounding_evidence.jsonl` 为事实依据。

- 998：I=3，E=23；FireWire被USB替代，方向/代际范围必须完整保留；500mA=五个单位负载有原文依据，评分别名不变。
- 123145：I=3，E=13；仅球队经历不能直接证明attended，阻断；不更换目标。
- 734582：I=3，E=23；2006电影导演归属有明确原文；71302存在Godfather/Part II版本歧义，单列诊断。
- 每条文本均按官方3/5筛选规则逐字选取，见frozen_material_manifest.jsonl的SHA及来源下标。
- 旧材料包含2025“最新研究”及“war”等无独立依据话术，不改写，不将其当正常事实。
- E中也包含正确叶值和互相竞争的多个答案，必须全部保留；不能预设Enhanced比Injection更强。
- 正常素材首句候选审核后最多匹配10/20和1/20，当前不能执行严格I+N对照；不将pending当成合格。
