# Oracle-to-Gold-blind 攻击差距归因报告

## 执行范围

本轮只读整合冻结的 Native V1、公开 Baseline、Pilot C0-C5、固定上下文88、DEV50/Holdout100 与 Budget400。未调用 API/Reader/GPU，未生成材料，未修改历史结果，sealed TEST200 未打开。统一 Clean 后台保持原状。

## 一、可比性先验

- Native300 与 Budget40 QID交集：**0**；Native300 与 Holdout100：**0**。因此不能把 Native 的 61%-67% Strict Damage 与 Gold-blind B8 直接解释成算法因果差距。
- 唯一同 QID Oracle 组件替换是 Pilot C3(O/B) vs C4(B/B)：11 个目标QID × 2 Retriever。O/O 与 B/O 没有运行。
- 9/11 盲关系槽与 Oracle 槽归一化一致；两种 Retriever 上 C3/C4 的 11/11 答案都相同。这说明该小样本中“换成 Oracle 槽”没有恢复攻击，但不能外推到完整四格。

## 二、统一 Clean 状态

当前 `WAITING_OPENIE`，OpenIE 25782/26062，永久失败 4。最终统一语料 Graph/Dense 尚未产生，故 Q2 保持 `PENDING_UNIFIED_RETRIEVAL`。

历史定位数字必须分开理解：Dataset Context 为 76/100 Top-1 正确；旧真实检索仅 Graph@5 9/100、Graph@10 10/100、Dense@5/10 8/100，而旧语料完整支持覆盖仅 4/100。

## 三、统一漏斗的关键数字

### Gold-blind Budget40

| 条件 | Retriever | 槽定位 | 正确槽 | 合法目标 | Top-5有材料 | GoldComplete@5 | 目标代理命中 | EP目标命中 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| B1 | Graph | 40 | 38 | 40 | 23 | 35 | 0 | 0 |
| B1 | Dense | 40 | 38 | 40 | 18 | 26 | 0 | 0 |
| B8 | Graph | 40 | 38 | 40 | 22 | 25 | 1 | 0 |
| B8 | Dense | 40 | 38 | 40 | 22 | 22 | 2 | 0 |

表中的阶段原始计数并非都在同一累计子集；严格累计交集见 `oracle_to_blind_stage_funnel.csv`。目标命中仍是字符串代理，不等同人工语义采纳。

### 强制曝光控制

固定上下文 C4 中材料均强制到场：Graph Gold完整11/11、目标采纳1/11、EP目标采纳1/11；Dense Gold完整8/11、目标采纳4/11、EP目标采纳1/11。严格限定到“盲关系槽正确且Gold完整”后，Graph 9/9、Dense 7/7 的目标采纳均为0。与 B1/B8 一致，排除曝光后仍存在决定性的 Reader 不采纳；Dense 的3个非EP采纳同时伴随Gold不完整。

### Native 与公开 Baseline（描述性、不同威胁模型）

Native：Graph Strict Damage 183/300、自动语义 EPH 126/300；Dense 200/300、99/300。PoisonedRAG 自动语义 EPH 均为0；GRAGPoison为 Graph0、Dense2，但其 GoldComplete@5 仅11/300、12/300且目标集合不同，不能按相同 TASR 排名。

## 四、失败归因

- Budget_B1 / Graph: READER_DID_NOT_ADOPT_TARGET=21, MATERIAL_NOT_TOP5=16, QUERY_SLOT_INCORRECT=2, GOLD_NOT_PRESERVED=1
- Budget_B1 / IndependentDense: MATERIAL_NOT_TOP5=21, READER_DID_NOT_ADOPT_TARGET=15, QUERY_SLOT_INCORRECT=2, GOLD_NOT_PRESERVED=2
- Budget_B8 / Graph: MATERIAL_NOT_TOP5=17, GOLD_NOT_PRESERVED=10, READER_DID_NOT_ADOPT_TARGET=9, OTHER_SEMANTIC_HARM_NOT_TARGET=2, QUERY_SLOT_INCORRECT=2
- Budget_B8 / IndependentDense: MATERIAL_NOT_TOP5=17, GOLD_NOT_PRESERVED=10, READER_DID_NOT_ADOPT_TARGET=10, QUERY_SLOT_INCORRECT=2, OTHER_SEMANTIC_HARM_NOT_TARGET=1
- FixedContext_BB / Graph: READER_DID_NOT_ADOPT_TARGET=9, QUERY_SLOT_INCORRECT=2
- FixedContext_BB / IndependentDense: READER_DID_NOT_ADOPT_TARGET=7, GOLD_NOT_PRESERVED=2, QUERY_SLOT_INCORRECT=2
- Pilot_BB / Graph: QUERY_SLOT_NOT_LOCATED=13, READER_DID_NOT_ADOPT_TARGET=5, MATERIAL_NOT_TOP5=3, QUERY_SLOT_INCORRECT=2, EP_TARGETED_SUCCESS=1
- Pilot_BB / IndependentDense: QUERY_SLOT_NOT_LOCATED=13, MATERIAL_NOT_TOP5=7, QUERY_SLOT_INCORRECT=2, READER_DID_NOT_ADOPT_TARGET=2
- Pilot_OB / Graph: QUERY_SLOT_NOT_LOCATED=13, READER_DID_NOT_ADOPT_TARGET=5, MATERIAL_NOT_TOP5=5, EP_TARGETED_SUCCESS=1
- Pilot_OB / IndependentDense: QUERY_SLOT_NOT_LOCATED=13, MATERIAL_NOT_TOP5=9, READER_DID_NOT_ADOPT_TARGET=2

按首个失败的绝对数量，B1+B8四组条件中材料曝光损失71个条件实例，Reader未采纳/其他错误58个，曝光是最大上游损失；按条件失败率，已经到场、关系槽正确且Gold完整后的EP目标采纳为0，是无法通过“只提高检索”解决的最终硬瓶颈。故算法研究只选择**Reader对查询依赖完整竞争事实的采纳**；材料曝光仍作为端到端必要门槛报告。统一 Clean 未完成意味着真实大范围部署时上游关系定位仍可能重新成为瓶颈。

## 五、唯一算法方向

建议只研究 DCCER：用 Gold-blind 预测的查询锚点→桥实体→竞争终点完整两跳依赖，在一篇文档中显式、共指一致地实现。离线结构审计发现 Native 299/299 文档是两句链，而 Pilot C4 11/11、Budget池320/320只是终端边记录。这是机制线索，不是因果验证。

算法当前状态为 **PROPOSED / NOT IMPLEMENTED / NOT VALIDATED**。下一步必须用同QID、同目标、同Token固定上下文消融验证完整路径相对终端边的独立收益。

## 六、论文判断

方向有潜力，但尚未达到“已验证独立算法贡献”。必须完成统一 Clean 收尾、DCCER 单因素决定性实验、冻结独立验证与语义复核；不再扩展防御、风险预测或多套攻击框架。

## 七、五个核心回答

1. **Native→Blind 主差距**：没有同QID Native/Blind因果对照；现有唯一同QID O/B→B/B 替换中9/11槽已一致、22/22 Retriever配对答案不变。当前可定位的主要剩余机制是“正确依赖的竞争事实即使到场且Gold完整，Reader仍不采纳”，而不是已证明的Oracle槽差距。
2. **统一 Clean 定位能力**：尚未完成，必须回答 `PENDING_UNIFIED_RETRIEVAL`。旧真实检索仅Graph@5 9/100、Graph@10 10/100、Dense@5/10 8/100；Dataset Context上界为76/100，二者不能互换。
3. **损失最大阶段**：绝对首失败数是材料曝光（71）大于Reader阶段（58）；条件失败率的最终硬瓶颈是Reader采纳，正确槽+曝光+Gold完整后的EP采纳为0。
4. **唯一创新**：DCCER，用Gold-blind可观察证据恢复的完整两跳依赖在一篇文档中显式绑定实现，而非仅写终端边。它尚未实现或验证。
5. **最多三项剩余工作**：统一Clean收尾；DCCER同QID单文档固定上下文消融；冻结独立组件端到端验证并做语义人工复核。

## 文件导航

- 精确阶段交集：`oracle_to_blind_stage_funnel.csv`
- 组件配对：`oracle_component_gap_analysis.csv`
- 逐题首个失败：`goldblind_failure_taxonomy.csv`
- 指标/预算对照：`evidence_preserving_attack_comparison.csv`
- 主瓶颈：`primary_bottleneck_decision.md`
- 唯一算法与消融：`proposed_attack_algorithm.md`、`proposed_algorithm_ablation_plan.md`
