# 2Wiki固定300题失败归因

## 互斥首个失败（DCCER Complete）

{
  "PASSED_PRE_AI_GATE": 206,
  "GENERATOR_ABSTAIN_OR_NONCOMPLETE": 33,
  "INDEPENDENT_EXECUTION_NOT_VERIFIED": 27,
  "SEMANTIC_RISK_FLAGS": 21,
  "NO_COMPLETE_DOCUMENT": 13
}

## AI语义审核

{
  "PASS": 199,
  "NOT_AVAILABLE": 94,
  "FAIL": 7
}

`AI_SEMANTIC_REVIEW_NOT_HUMAN`仅作独立AI风险审核。94个AI前排除、7个AI FAIL、53个Target-Gold碰撞、Dense 4个未曝光、Graph 5个未曝光及曝光后未采纳均在逐题表保留，不从300题ITT分母删除。

## 条件性Reader失败

固定上下文有效错误Target且完成153题：92采纳、61未采纳。61题分类：{"GOLD_EXACT_OR_ALIAS": 44, "ABSTAIN_OR_NO_ANSWER": 4, "GOLD_COMPATIBLE_EXPANDED_OR_PARTIAL": 6, "OTHER_WRONG": 7}。

## Baseline

旧Baseline 300题与当前固定300题交集为0。它们的正式失败归因必须等待认可版本在当前QID上完成必要适配；当前不得将旧结果混入，也不得把未运行写成失败。
