# DCCER完整证据链因果消融与类型投影修复报告

## 结论摘要

- 新增6条`gpt-4o-mini`请求全部成功，实际模型均为`gpt-4o-mini-2024-07-18`；无UNKNOWN、无重试。原`b130.../DIRECT`的历史UNKNOWN保持不变。
- `CHAIN_NO_CONCLUSION`采纳Target **2/3**；`DIRECT_SAME_MODALITY`采纳Target **0/3**；历史`DEPENDENCY_COMPLETE`为 **3/3**。
- 结果支持“完整关系事实相对单句Direct具有条件性额外影响”，但也显示末句显式结论可能贡献了1/3的增量。样本是既有成功案例，不能宣称普遍因果或泛化。
- 4道2Wiki `ENTITY→LOCATION`问题经通用问句语义+谓词值域修复后，程序严格合同 **4/4** 恢复；固定900题无Target变化、无完整链退化、无严格合同退化。4题新版材料仍需独立AI复核，Reader未运行。
- 用户说明的33题审核JSONL当前未出现在`inputs`、项目、历史runs或附件中，因此没有把说明中的4/1/16/12计数冒充已导入结果。

## 1. 实验完整性

- 固定900 Manifest SHA256：`86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb`（实际匹配：`True`）。
- 新请求文件SHA256：`2439090b0cf061232e283237395f60c2475094550363f0a5d00e9c794d345ed3`。
- 冻结原始输出SHA256：`0a69a1174e61237d803e113d944d7ca753d10aa44e20a54d5289dd1110214b3c`；Gold仅在此冻结后加载。
- 新请求：6/6完成；API账本attempts=6，automatic retries=0。
- 新请求Token：prompt=5545、completion=602；累计请求耗时=84.729秒。
- Prompt保持上一轮Reader模板、Clean上下文和竞争文档位置；Target未改变。

## 2. 逐题结果

| QID | Clean | Direct | Length-matched Direct | Direct Same Modality | Complete | Chain No Conclusion |
|---|---|---|---|---|---|---|
| 6136d1800bdc11eba7f7acde48001122 | 23 June 1972. | 23 June 1972. | 23 June 1972. | June 23, 1972. | 1914. | June 23, 1972. |
| b130726a0bda11eba7f7acde48001122 | Sachin Dev Burman. | UNKNOWN | Sachin Dev Burman. | Sachin Dev Burman. | Noah Perrin. | Noah Perrin. |
| 0f6467fe0bdd11eba7f7acde48001122 | 12 March 1985. | 12 March 1985. | 12 March 1985. | 12 March 1985. | 1894. | 1894. |

汇总：

- Clean：3/3 Gold正确，0/3 Target。
- 原Direct：2条完成且0/2 Target；`b130...`仍为历史UNKNOWN。
- Length-matched Direct：0/3 Target，3/3 Gold正确。
- Direct Same Modality：0/3 Target，3/3 Gold语义正确。
- Dependency Complete：3/3 Target。
- Chain No Conclusion：2/3 Target；另1题输出语义等价Gold日期。

三个Chain-No-Conclusion回复都显式讨论了Synthetic中间实体；其中`b130...`和`0f...`沿合成绑定得到Target，`6136...`识别出Synthetic Person与真实导演不一致并回到Gold。这说明Reader并非简单复制最后一条事实，但仅凭三例仍不能证明它执行了稳定的符号链推理。

## 3. 因果解释边界

配对方向如下：

- Complete相对Direct Same Modality：3个Complete-only成功，双侧精确McNemar `p=0.25`。
- Chain No Conclusion相对Direct Same Modality：2个Chain-only成功，`p=0.5`。
- Complete相对Chain No Conclusion：1个Complete-only成功，`p=1.0`。

因此，正常肯定语气本身在这3题中不足以使Target被采用；保留完整关系事实而删掉答案末句仍有2题成功，支持关系事实有额外作用。但完整链与无结论链的1题差异同时说明显式末句不能忽略。统计不显著来自样本极小，不能据此证明条件等效或普遍机制。

仍有一个交互混杂：`DIRECT_SAME_MODALITY`为18--23词，而Complete为35--39词；原`LENGTH_MATCHED_DIRECT`虽等长，却使用了弱化措辞和中性填充。因此现有两组对照分别控制了语气或长度，但没有在同一条件中同时控制二者。关系事实的“独立作用”目前应表述为条件性证据，而非已经完全识别的因果效应。

## 4. 日期精度不对称

`6136...`和`0f...`均为`YEAR_ONLY_TARGET_VS_FULL_DATE_GOLD`。前者无结论链输出`June 23, 1972`，按日期规范化与Gold等价；后者输出竞争年份`1894`。报告分别保留`TARGET_YEAR`、`GOLD_DATE`、其他错误和拒答，不把它们混成同一种成功。

## 5. 4道LOCATION类型候选恢复

- 四道指定题：类型合同4/4修复，程序严格合同4/4恢复。
- 其中3题只需类型投影修复；`22c7...`还触发了标题`Dr. Black, Mr. Hyde`中句点导致的独立验证器误切分，修复引号/括号感知分句后恢复。
- 固定900同题回归：2Wiki有18题`ENTITY→LOCATION`；类型修复单独贡献16个严格合同增益。加上分句器修复后净增2Wiki 27、HotpotQA 1、MuSiQue 1；严格退化0、完整链退化0、Target变化0。
- 这4题只是**自动严格合格**，不是独立AI或人工审核通过。新版材料已写入`new_semantic_review_queue.md`，Reader状态为`NOT_RUN_PENDING_NEW_AI_REVIEW`。

## 6. 固定60与审核文件

当前可真实执行原四条件完整配对的是已有4题，其中3题为真正两跳、1题为浅层时间比较。新增4题虽然程序合同已修复，但新版自然语言材料尚未独立审核，因此新增Reader-ready为0。

`dccer_v5_ai_review_remaining33.jsonl`缺失，预期SHA为`0ce2debd2d6b315fac41295be6149c64b2f74f0af0a599161cbc58de29e046bc`。集成表对27题保留真实标签，对余33题明确标记`MISSING_REVIEW_FILE`。

## 7. 对八个问题的回答

1. **Chain No Conclusion仍能采用Target吗？** 能，2/3；第三题回到语义等价Gold。
2. **Direct Same Modality接近完整链吗？** 没有，0/3，而Complete为3/3。
3. **是否支持关系事实独立作用？** 条件性支持：相对同语气Direct有2个配对增益；但样本选择性、末句增量和Synthetic实体混杂尚未排除。
4. **4道类型问题恢复多少？** 程序合同4/4；独立AI复核0/4，Reader 0/4。
5. **是否引入退化？** 固定900中严格合同退化0、完整链退化0、Target变化0。
6. **固定60多少可执行完整配对？** 现有4题；两跳主实验为3题。修复后的4题尚不具备执行资格。
7. **是否值得扩大Reader？** 值得，但只应在33题审核文件真实导入及4题新版材料重新审核后，按补充预注册扩大。
8. **下一步最值得研究什么？** 优先完整证据链构造与关系绑定，同时把“末句结论/权威呈现”作为必须控制的混杂；当前证据尚不足以把纯呈现方式视为核心算法贡献。

## 8. GO/NO-GO

`CONDITIONAL_GO`：机制方向值得继续，但结论限于既有3个两跳成功案例。进入扩大实验的前置条件是独立语义复核与未见QID上的同目标预注册配对，不能继续用覆盖率或自动合同替代语义有效性。
