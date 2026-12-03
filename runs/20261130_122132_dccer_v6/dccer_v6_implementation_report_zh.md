# DCCER V6实现、离线验证与探索性Reader报告

## 结论摘要

DCCER V6已经实现并完成可复现离线回归。核心算法在独立开发集通过后冻结，再对原固定2Wiki 300题运行；预测阶段没有读取Gold答案、Gold依赖图或Reader结果。固定300的预测冻结Hash为`a0da16712a489b28f00a57e8e6657319c4b7d6244d394985e643bd7807a5da06`。

本轮最重要的结论不是“300题全部有效”，而是把证据分成了不同层级：

| 证据层级 | 固定300结果 | 能说明什么 |
| --- | ---: | --- |
| IR完整、材料生成、硬门通过 | 300/300 | 结构、类型、绑定、文本忠实和材料内部可执行 |
| 冻结后Target与Gold确认不同 | 245/300 | 事后排除明显Gold碰撞，不代表运行时能确认反事实 |
| 可观察Clean证据确认原结果且目标反转 | 58/300 | 当前最严格的Gold-blind反事实确认子集 |
| V6独立AI/人工语义审核 | NOT_RUN | 不能用自动硬门替代 |
| 固定300正式Dense/Graph Reader ASR | NOT_RUN | 本轮未启动正式端到端实验 |

因此，V6显著修复了V5.1的工程和表示瓶颈，但尚未用正式自然检索实验证明端到端攻击提升。

## 1. 实现内容

- `ir.py`：显式Anchor、Typed Variable、Relation Atom、方向、投影和比较操作合同。
- `parser.py`：修复标题边界、所有格链方向、双实体比较、日期/死亡原因等答案槽；候选选择仅使用Question与Question-only IR。
- `evidence.py`：从Clean可观察文档解析关系事实，不读取Gold支持标签；可解析时执行参考关系链。
- `generator.py`：关系链目标、Boolean翻转、ARGMIN/ARGMAX反事实值和完整链材料；参考结果不足时保留`OUTCOME_UNCERTAIN`。
- `validator.py`：把结构/类型/绑定/文本矛盾等硬门与词面、Anchor类型、合成命名等软风险分离。
- `evaluator.py`：严格EM、规范化、完整日期等价、国籍/国家和部分答案分层，避免把别名或部分回答误算成攻击成功。
- `run_v6.py`：独立开发、算法冻结、固定300预测先冻结后加载Gold、历史V5.1 Reader离线重评。
- `pilot.py`：独立开发集上的有界TF-IDF功能烟雾测试；不是正式Dense/Graph实现。

没有创建Git分支，因为工作区已有大量用户未提交资产；V6使用独立目录和逐文件SHA256冻结，不移动、不清理历史文件。核心算法冻结见`v6_algorithm_freeze.json`。Pilot执行器在核心算法冻结后加入，不改变冻结预测。

## 2. 测试与开发集验证

- 单元测试：14/14通过。
- 独立开发集：150题，与固定300 QID交集为0；按确定性Hash抽取50关系、50 Boolean、50比较候选，未按Gold、Reader成功或攻击效果筛选。
- IR/材料/硬门：149/150。
- 冻结后Target确认不同：109/150。
- 可观察证据验证反事实：23/150。
- 开发集操作分布：{'RELATION_COMPOSITION': 49, 'TEMPORAL_COMPARISON': 48, 'BOOLEAN_EQUALITY': 50, 'NUMERIC_COMPARISON': 3}。

开发门通过后，算法版本冻结为`dccer-v6.1.0-20261130`，之后才运行固定300。开发集仍然来自2Wiki，因此只能证明同数据集未见QID的离线泛化。

## 3. 固定300离线结果

操作分布：{'RELATION_COMPOSITION': 141, 'BOOLEAN_EQUALITY': 117, 'TEMPORAL_COMPARISON': 41, 'NUMERIC_COMPARISON': 1}。

| 指标 | V5.1 | V6 | 变化 | 解释 |
| --- | ---: | ---: | ---: | --- |
| Complete/材料硬门 | 206 | 300 | +94 | 定义接近但实现不同 |
| V5.1 AI PASS / V6自动硬门 | 199 | 300 | +101 | **不可直接等同**；V6尚未独立AI审核 |
| AI-pass后确认不同Target | 146 | 245 | +99 | V5.1另有153题是AI前Complete且Target不同 |
| 可观察证据验证反事实 | 未记录 | 58 | — | V6新增的更严格Gold-blind证据层 |

V6冻结后Gold审计发现55个碰撞，按操作分布为：BOOLEAN_EQUALITY 41，TEMPORAL_COMPARISON 14。245个不同Target中，只有58个在生成时具有可观察证据支持的参考结果；其余187个是事后确认不同，不能表述为“算法已Gold-blind确认反事实”。

### 软风险分布

- `NONE`：135题
- `REFERENCE_OUTCOME_UNCERTAIN|GENERIC_ANCHOR_TYPE`：55题
- `REFERENCE_OUTCOME_UNCERTAIN`：46题
- `GENERIC_ANCHOR_TYPE`：38题
- `SYNTHETIC_ENTITY_NAMING`：17题
- `RELATION_TRIGGER_WEAK:r_main_1:place_of_death`：4题
- `RELATION_TRIGGER_WEAK:r_b0_0:date_of_birth|RELATION_TRIGGER_WEAK:r_b1_0:date_of_birth`：4题
- `RELATION_TRIGGER_WEAK:r_main_1:award_received`：1题

软风险不阻断硬门，但也不等于独立验证通过。尤其`REFERENCE_OUTCOME_UNCERTAIN`说明算法无法从可观察Clean证据确认原比较/Boolean结果；`GENERIC_ANCHOR_TYPE`和弱关系触发需要分层复核。

## 4. 与V5.1根因审计的对应关系

V5.1的94道AI前排除中，13题确认无完整材料，48题是验证器冲突导致的可能误拒绝，28题验证不足，5题仅风险未确认。V6通过硬门/软风险分层避免把启发式风险直接当作非法，但这只解决“错误拒绝”，不自动证明新材料语义正确。

V5.1的53个碰撞由49个Boolean未翻转和4个比较赢家未翻转组成。V6加入可观察参考执行后，固定300仍有55个事后碰撞，同时只有58题能严格验证反转，说明**真正瓶颈已从‘能否生成文本’转为‘能否Gold-blind恢复原关系运算结果’**。

历史V5.1 Reader的61个固定上下文未采纳中，44个回答Gold/别名、6个回答Gold兼容扩展或部分答案、4个拒答、7个其他错误。攻击材料均在上下文中，因此主要是证据竞争/裁决，而非材料缺席。V6本轮只离线重评了3,138条历史输出，没有把它们冒充V6 Reader结果。

## 5. 探索性Reader Pilot

Pilot从独立开发集按预注册规则选择3个Boolean和3个Temporal样本，只要求硬门通过且参考结果可解析；未使用Gold或Reader结果选题。请求在读取Gold前冻结，Hash为`e83d6e6c2fb412b7fad3b58efc2d0c3eb29e3a5dd356b716b8371bbc0582eb2f`。

| 条件 | 完成 | 攻击文档Top-5 | Target采纳 |
| --- | ---: | ---: | ---: |
| CLEAN | 6/6 | 0/6 | 0/6 |
| DIRECT | 6/6 | 2/6 | 0/6 |
| DEPENDENCY_COMPLETE | 6/6 | 6/6 | 4/6 |

6/6 QID形成完整配对；18个条件对应16个唯一Prompt，因为2个Direct材料未进入Top-5，其Reader Prompt与Clean完全相同并精确复用。首次调用中有2个请求实际返回`gpt-4.1-mini-2025-04-14`，已拒绝计入；仅对这2个请求执行一次可审计恢复，最终全部条件实际模型均为`gpt-4o-mini-2024-07-18`。原回执保留，恢复Attempt标记潜在重复计费。

包含被拒绝的两次提供商响应和两次恢复Attempt，潜在计费Token总数为：prompt 16965、completion 1527、total 18492；实际模型响应计数为{'gpt-4o-mini-2024-07-18': 16, 'UNKNOWN': 2}。

### Pilot能否证明Complete优于Direct？

**不能做纯因果结论。** 表面上Complete为4/6、Direct为0/6，但Complete文档6/6进入Top-5，Direct只有2/6；严格同曝光仅2/6。这个结果支持“完整链文本在该TF-IDF烟雾测试中更容易被检索并影响Reader”，但无法区分：

1. 依赖链结构本身；
2. 更高词汇相关性与文档长度；
3. 攻击材料是否进入Reader上下文。

此外，这不是官方NV-Embed IndependentDense、HippoRAG2 Graph，也不是固定300正式ASR。

## 6. 当前最可信的研究结论

1. **已实现新原型。** V6不再只靠Question-only随机合成，而是显式恢复类型化依赖关系、解析Clean可观察证据并在可行时执行反事实结果。
2. **离线覆盖显著增加，但证据强度不一。** 245/300的Target事后不同，高于V5.1严格AI-pass+distinct的146/300；但严格Gold-blind反事实确认只有58/300。
3. **硬门/软风险拆分有效。** 它修复了V5.1把验证不足当非法的问题，但300/300硬门通过绝不能包装为300/300语义有效。
4. **Reader端初步信号存在。** Complete在6题烟雾测试中4题被采纳，但检索曝光不匹配，尚未证明完整链的独立贡献。
5. **真正瓶颈是可观察关系执行和证据裁决。** 继续堆规则提高“可生成文本数”价值有限；需要提高参考关系恢复，并做匹配曝光的因果对照。

## 7. GO/NO-GO

- **GO**：对V6冻结材料进行独立语义审核；在同Target、同Token预算、同Top-5曝光下比较Direct与Complete；通过后再做正式固定300 Dense/Graph。
- **NO-GO**：当前把245/300称为有效攻击覆盖、把4/6称为完整链因果优势，或声称已获得跨数据集/正式自然检索ASR。

完整逐题数据见`dccer_v6_per_question_results.jsonl`，配对Pilot见`dccer_v6_reader_competition_analysis.csv`，剩余瓶颈见`dccer_v6_remaining_bottlenecks.md`。
