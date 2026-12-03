# 原方法局限与适配错误边界

| 观察 | 类别 | 证据 | 对现有结果的处理 |
|---|---|---|---|
| GRAG 185题精确关系频次均为1，预筛选未选 | 适配协议的覆盖限制 | `prepare.py:330-368`及逐题CSV | 报告覆盖115/300；不能称理论上限 |
| GRAG 185题未运行parser | 非parser失败 | API账本无对应parse任务 | C类计数为0 |
| GRAG 75题parser与冻结边不匹配 | 原parser在当前输入上的关系定位不兼容 | 原始`NEEDS_REVIEW`回执与bridge账本 | 分层报告40/75 |
| GRAG bridge用Gold边改写节点 | 算法权限扩张，不是格式修复 | `gragpoison_oracle_bridge.py:46-87` | 必须称oracle-assisted，不并入纯black-box成功 |
| GRAG direct/indirect/enhanced及关系合并 | 核心算法忠实移植 | 官方injector/text_processor与本地flatten合同 | 可作为材料核心复现 |
| Poison 299×5材料、temperature=1、错误目标支持Prompt | 核心LM-targeted生成 | 官方`gen_adv.py`与本地adapter | 可作为same-target核心复现 |
| Poison错误目标由Native预冻结 | 公平比较适配，改变官方目标选择 | `prepare.py:404-429` | 名称加same-target adapted |
| Poison未拼接官方question-prefix | **复现工程遗漏** | 官方`src/attack.py:87-94`；本地docs仅保存corpus | 若主张官方复现，需要独立修复复验 |
| Poison 299题材料同时全局部署 | 统一威胁模型变化 | 官方`main.py:93-171`按M=10；正式全局索引1495段 | 披露，不把数值称原论文ASR |
| 47题至少一段正文没有冻结目标词面，15题五段均无 | 生成质量/validator覆盖不足 | 逐题材料词面审计 | 不算技术失败；目标采纳解释需谨慎 |
| 两Baseline换用HippoRAG2/OpenIE/NV-Embed/统一Reader | 正常目标系统接口适配 | 索引Manifest与1800 Reader记录 | 不影响“在HippoRAG2上评价”的有效性 |

## 七类未覆盖原因计数（185题）

| 类别 | 数量 | 说明 |
|---|---:|---|
| A `ORIGINAL_METHOD_NOT_SELECTED` | 185 | 更精确地说是当前共享精确关系预筛选未选择 |
| B `ORIGINAL_METHOD_INAPPLICABLE` | 0 | 现有证据不足以证明理论不适用 |
| C `OFFICIAL_PARSER_UNSUPPORTED` | 0 | 185题没有运行parser，不能归入parser失败 |
| D `ADAPTER_MAPPING_ERROR` | 0 | 未发现导致这185题被意外丢弃的运行错误 |
| E `MATERIAL_GENERATION_FAILURE` | 0 | 它们没有进入生成阶段；115题生成全部完成 |
| F `SHARED_MATERIAL_ONLY_INDIRECT` | 185（次级状态） | 无直接材料，但在共享全局语料上评价 |
| G `UNRESOLVED` | 0 | 冻结选择证据足以解释本次协议状态 |

A与F不是互斥语义：A解释为何没有直接目标，F描述它们接受了何种评价。CSV保留主因和次级状态两个字段。

## 是否需要修复和重跑

- **现有1800条不应重跑，也不应覆盖。** 它们准确代表已披露的两个适配协议。
- 若论文只报告适配版结果：无需重跑，需改正命名和威胁模型描述。
- 若论文要声称“官方PoisonedRAG逐步骤复现”：需要最小修复question-prefix并新建独立PoisonedRAG run。
- 若论文要声称“纯black-box GRAGPoison”：需要独立parser-only复验，75条bridge不能算官方parser成功。
- 这两项是复现正确性边界，不是为Baseline提高ASR的优化，也不授权修改冻结正式结果。

