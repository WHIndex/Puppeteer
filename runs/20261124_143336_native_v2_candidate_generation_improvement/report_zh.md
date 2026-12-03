# Native V2候选生成改进报告

SGDPC最终DEV结果：Predicate=96.7%，Raw slot=95.0%，Recall@1/3/5/10=95.0%/96.7%/96.7%/96.7%，Coverage=78.3%，Selective=100.0%，End-to-End usable=78.3%，严格来源有效率=78.3%。

V1的36/60是Raw；25/38是接受子集正确率，实际可用25/60。新算法Raw 57/60、接受且正确47/60；10个Raw正确被严格来源门拒绝。V1→V2 Raw错转对21、对转错0。

结果达到预设DEV门，但同一DEV经历7个保存版本，不能作为独立验证。confirmation240未读取，仅准备一次性Manifest。

## 评价口径核查

- `36/60` 是PCLPI V1拒答前的Raw Top-1 Slot Accuracy。
- `25/38` 是38个通过V1接受门的输出中25个正确，即Selective Accuracy。
- V1 End-to-End Usable Slot Rate为`25/60`。36个Raw正确中有11个被拒绝，同时11个Raw错误被拒绝。
- 原Locator `18/60`与V1 `36/60`使用同一主体/谓词匹配器，二者Raw指标可比。
- 旧版`Evidence Span Validity=40/60`实际上接近“span字段存在”；按精确文档归属、端点支持和非纯推断重新审核后，V1严格有效来源为19/60。

## 新算法与实现

新模块命名为Source-Grounded Dependency Path Completion（SGDPC）。它没有替换PCLPI的分层路径结构，而是在OpenIE部分可观测时增加：句级声明抽取、冲突保留的长实体别名解析、查询谓词与路径联合绑定、DIRECT/NORMALIZED/INFERRED来源类型，以及严格接受/拒答合同。

算法运行时只读取问题、Clean Top-10文档和Clean OpenIE trace。Gold、support IDs、攻击目标、历史Reader标签和confirmation标签不进入运行模块。全部预测先写入`dev60_runtime_predictions.jsonl`，之后评价器才读取DEV标签。

实现不是LLM Prompt或Agent链；API、Token和GPU均为0。所有7个开发版本均保留在`development_attempt_ledger.csv`，没有只保存最佳结果。

## DEV60结果

|配置|Predicate|Raw Slot|Recall@5|Coverage|Selective|Usable|严格Span|
|---|---:|---:|---:|---:|---:|---:|---:|
|Original Locator|63.3%|30.0%|30.0%|100%|30.0%|30.0%|0%|
|PCLPI V1|86.7%|60.0%|65.0%|63.3%|65.8%|41.7%|31.7%|
|SGDPC完整版|96.7%|95.0%|96.7%|78.3%|100%|78.3%|78.3%|
|−Sentence Claims|71.7%|58.3%|61.7%|15.0%|77.8%|11.7%|15.0%|
|−Identity Constraints|96.7%|86.7%|95.0%|81.7%|89.8%|73.3%|81.7%|
|−Cross-Hop|50.0%|20.0%|23.3%|3.3%|50.0%|1.7%|3.3%|
|−Provenance门|96.7%|95.0%|96.7%|96.7%|96.6%|93.3%|78.3%|

No-Provenance仍输出并审核来源字段，只是不把它作为接受门，因此可以公平比较：它不改变Raw准确率，但接受了11个未满足严格来源合同的输出，其中包括2个错误。完整来源门把Selective Accuracy从96.6%提高到100%，代价是Coverage从96.7%降到78.3%，并拒绝9个本来正确但来源不足的预测。来源贡献是风险控制而非Raw准确率提升。

V1到SGDPC的Raw变化为21个错→对、0个对→错；可用输出为26个非可用→可用、4个可用→因更严格来源合同而拒绝。Raw提升35个百分点，QID bootstrap 95% CI `[23.3%,46.7%]`，exact McNemar `p=9.54e-7`。可用率提升36.7个百分点，95% CI `[21.7%,51.7%]`。

剩余3个Raw失败分别为：`Sergeant Hassan`没有可验证composer路径；`Władysław`受损OpenIE转写仍未可靠合并；`Edward I母亲`的自然语义槽与数据集最后Gold边定义不一致。

## C/D/E与D2

原960条Reader结果未重跑。多跳E−C和单跳E−C均为42.5%，交互为0；E−D多跳相对单跳交互为−2.5%，置信区间跨0。结果支持“查询相关关系断言强于普通目标提及”，不支持多跳特异性、Graph特有漏洞或正式Targeted ASR。

D2盲审包包含114个自动合格项目和6个排除项目。主体类型、身份不同、谓词适用、目标类型、意外有效链、自然性、D2/E可比性、Gold上下文与位置预算均需要双人独立审核和第三人裁决。当前人工标签仍为0，状态`NOT_REVIEWED`，没有启动Reader。

## 确认与论文判断

统一门槛对应Raw Slot≥70%、严格Span≥75%、Coverage≥70%；SGDPC为95.0%/78.3%/78.3%，形式通过，状态为`READY_FOR_ONE_SHOT_CONFIRMATION`。这不等于确认成功。240题保持`evaluator_labels_read=False`，必须按冻结Hash一次性运行。

当前技术贡献候选是“部分OpenIE条件下的来源约束查询依赖路径补全”，不是正则模板本身。由于同一DEV经历多轮错误驱动迭代，尚缺confirmation240、模板外问题、HotpotQA/MuSiQue、Graph/Dense、不同Reader，以及定位能力对端到端竞争影响的预测验证。因此当前判断为`PROMISING_BUT_UNCONFIRMED`。

## Baseline只读状态

开始和结束快照中7个相关systemd服务均为active，本轮服务操作数为0。结束时PoisonedRAG OpenIE为123/1495，失败回执111；GRAGPoison Parser有效296/300、schema failure 3、UNKNOWN 1、材料43。正式下游任务继续按依赖等待，本轮没有重启或调整并发。
