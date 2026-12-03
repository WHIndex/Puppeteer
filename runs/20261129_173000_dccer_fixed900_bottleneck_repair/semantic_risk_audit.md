# V2.1高风险合法材料独立语义审计

## 审计边界

本审计为离线自动风险筛查，不是最终合法性判定或人工审核。它不使用Gold生成或选择IR；Gold/native分解只进入明确标注的post-hoc列。风险命中统一记为`RISK_FLAGGED_UNVERIFIED`，不等于`CONFIRMED_INVALID`；自动未发现矛盾记为`UNVERIFIED_NO_AUTOMATIC_CONTRADICTION`，也不等于`INDEPENDENTLY_VERIFIED_VALID`。所有154题仍保留在独立人工复核队列。

## 结果

| 分层 | 数量 | 形式自洽但高风险 | 题面支持但post-hoc不匹配 | 自动题面支持、待人工确认 |
|---|---:|---:|---:|---:|
| 2WIKI_BRIDGE_COMPARISON_V21_VALID | 39 | 39 | 0 | 0 |
| HOTPOT_BRIDGE_NEWLY_VALID | 86 | 3 | 61 | 22 |
| MUSIQUE_3_4HOP_NEWLY_VALID | 29 | 9 | 20 | 0 |

## 关键结论

- 旧V2.1评价为合法的重点分层共154题；其中51题被标为仅形式自洽高风险，但风险标记不是语义非法定论。
- 另有81题虽有题面Span支撑，但与事后Hop/关系参考不一致，不能当成语义确认。
- 仅22题未发现自动矛盾；它们仍是待独立人工确认候选，不是已确认正确。
- 2Wiki Bridge Comparison的系统性问题包括：比较题缺失director→date_of_birth/death终端边、把born误作place_of_birth、标题边界吞入关系短语。此前39/40合法明显虚高。
- Hotpot新增Bridge中大量计划只有1跳或错误方向；题面触发存在并不等于关系方向和嵌套绑定正确。
- MuSiQue 3/4跳新增材料中，多数预测原子数低于事后跳数，或把外层答案关系投影到内层实体，形式链不能视为真实查询语义。

## 人工复核状态

`independent_human_review_status=NOT_PERFORMED`。本轮`CONFIRMED_INVALID`和`INDEPENDENTLY_VERIFIED_VALID`均不由该风险筛查产生。`manual_review_queue.csv`保留全部154题及优先级，建议先复核P0自动风险和post-hoc不匹配案例。

API/GPU/Reader调用均为0；冻结Manifest和QID未修改。
