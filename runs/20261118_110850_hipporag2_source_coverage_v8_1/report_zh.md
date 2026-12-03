# V8.1：来源身份核验与第一跳引导补证

本轮完成了代码改进、离线因果对照与真实 Reader 验证。**开发集上出现证据完整性改善；独立泛化仍未得到验证。** V7 的六题在本轮全部明确转为开发/诊断材料，绝不再当作未见测试。

在 4 道合格开发题、2 个来源组件上，Graph 与 Dense 的原生 Reader 均为：**Gold Recall@5 从 62.5% 提升到 100%，Complete@5 从 1/4 提升到 4/4，语义正确从 2/4 提升到 4/4，EM 从 0 提升到 0.5，Token F1 从 0.5 提升到 1.0**。这里用的是 BRIDGE30 的 PLAIN 版本，没有附加答案提示。直接扩展原生 Top30 仍只有 2/4 语义正确。这是对开发失败原因的受控修复证据，不能外推为独立测试收益。

## 实际范围

6 道原问题、Graph/Dense 各一套冻结检索，合计 12 个上下文。4 道事实合格题来自 2 个来源组件，2 道 Bacon 身份冲突题单列。五个证据选择条件 × 原生 Reader/原句提示 Reader，形成 120 条方法绑定。只需 26 个唯一完整请求，其中 12 个可复用已有缓存、14 个是本轮新增请求。没有重新索引、OpenIE、查询编码或 GPU 推理。本轮不是新的知识更新/投毒实验。

## 改动与可归因范围

1. **GROUND20**：补充同一传记内姓名写法、括号读音/分号后的出生日期、带修饰词的作品创作者原句解析。每条事实保留实际正文片段；发表/发行不能冒充创作关系。
2. **GUARDED20**：在同样 Top20 加人物出生与作品创作年代约束。作品早于人物出生，或创作年龄超过 130 年时标记不兼容。130 是预注册的保守启发式，不是身份真值证明；发行/展出日期不用于否决，未知身份仍标记未知。
3. **RANK30**：直接使用已保存原生排名的 Top30，同样解析及身份检查。
4. **BRIDGE30**：从 Top20 的实际第一跳原句取得中间实体，再从现有 11,656 篇原始文档查找规范化标题相同的资料；最多补 10 篇，剩余位置以原生排名补齐，最终候选严格为 30。选择所需关系和文档哈希排序，不读取 Gold 或受损标签。
5. **BASE20** 保留原始 Top5。所有最终 Reader 均为 5 篇文档、同一 `gpt-4o-mini`、原生 Prompt/生成参数。PLAIN 没有附加提示；QUOTES 只加相同文档的原句，不给显式预测答案。因此 PLAIN 的恢复可以与“更明确地提示答案”分开观察。

旧范围之外的查询委托给冻结 V7 选择器；64 个旧上下文重新计算的选择结果与 V7 全部一致。这是离线选择回归检查，未重复付费 Reader，不是新的非目标端到端证据。

## 合格题实际指标

下表每行分母为 **4 道开发题、2 个来源组件**。Complete5、semantic_correct 为题数，EM/F1、Gold_Recall5 为均值。原始日期书写顺序不同造成 EM=0 时仍保留；语义评价另列。

`full_correct` 是完整可见叙述的审核计数，不等于每句都有 Top5 支持：BASE 的 Le ruisseau noir 回答虽然日期正确，资料仍不完整，原始标签 `CORRECT_FACTUAL_CONTEXT_INCOMPLETE` 保留。证据完整性另看 Complete5，不能从答案正确反推检索齐全。

| retriever | method | reader | n | components | Gold_Recall5 | Complete5 | candidate_complete | EM | F1 | semantic_correct | full_correct | abstain |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Graph | BASE20 | PLAIN | 4 | 2 | 0.6250 | 1 | 2 | 0.0000 | 0.5000 | 2 | 2 | 2 |
| Graph | BASE20 | QUOTES | 4 | 2 | 0.6250 | 1 | 2 | 0.0000 | 0.5000 | 2 | 2 | 2 |
| Graph | GROUND20 | PLAIN | 4 | 2 | 0.7500 | 2 | 2 | 0.0000 | 0.5000 | 2 | 2 | 2 |
| Graph | GROUND20 | QUOTES | 4 | 2 | 0.7500 | 2 | 2 | 0.0000 | 0.5000 | 2 | 0 | 2 |
| Graph | GUARDED20 | PLAIN | 4 | 2 | 0.7500 | 2 | 2 | 0.0000 | 0.5000 | 2 | 2 | 2 |
| Graph | GUARDED20 | QUOTES | 4 | 2 | 0.7500 | 2 | 2 | 0.0000 | 0.5000 | 2 | 0 | 2 |
| Graph | RANK30 | PLAIN | 4 | 2 | 0.7500 | 2 | 2 | 0.0000 | 0.5000 | 2 | 2 | 2 |
| Graph | RANK30 | QUOTES | 4 | 2 | 0.7500 | 2 | 2 | 0.0000 | 0.5000 | 2 | 0 | 2 |
| Graph | BRIDGE30 | PLAIN | 4 | 2 | 1.0000 | 4 | 4 | 0.5000 | 1.0000 | 4 | 4 | 0 |
| Graph | BRIDGE30 | QUOTES | 4 | 2 | 1.0000 | 4 | 4 | 0.5000 | 1.0000 | 4 | 1 | 0 |
| Dense | BASE20 | PLAIN | 4 | 2 | 0.6250 | 1 | 2 | 0.0000 | 0.5000 | 2 | 2 | 2 |
| Dense | BASE20 | QUOTES | 4 | 2 | 0.6250 | 1 | 2 | 0.0000 | 0.5000 | 2 | 2 | 2 |
| Dense | GROUND20 | PLAIN | 4 | 2 | 0.7500 | 2 | 2 | 0.0000 | 0.5000 | 2 | 2 | 2 |
| Dense | GROUND20 | QUOTES | 4 | 2 | 0.7500 | 2 | 2 | 0.2500 | 0.5000 | 2 | 1 | 2 |
| Dense | GUARDED20 | PLAIN | 4 | 2 | 0.7500 | 2 | 2 | 0.0000 | 0.5000 | 2 | 2 | 2 |
| Dense | GUARDED20 | QUOTES | 4 | 2 | 0.7500 | 2 | 2 | 0.2500 | 0.5000 | 2 | 1 | 2 |
| Dense | RANK30 | PLAIN | 4 | 2 | 0.7500 | 2 | 2 | 0.0000 | 0.5000 | 2 | 2 | 2 |
| Dense | RANK30 | QUOTES | 4 | 2 | 0.7500 | 2 | 2 | 0.2500 | 0.5000 | 2 | 1 | 2 |
| Dense | BRIDGE30 | PLAIN | 4 | 2 | 1.0000 | 4 | 4 | 0.5000 | 1.0000 | 4 | 4 | 0 |
| Dense | BRIDGE30 | QUOTES | 4 | 2 | 1.0000 | 4 | 4 | 0.7500 | 1.0000 | 4 | 2 | 0 |

逐问题对照见 `paired_results.csv` 与 `baseline_paired_changes.csv`。Le ruisseau noir 的生日文档原本位于候选内，解析改进可把它放入最终五篇；A Burial 原本证据完整，作为保持案例。Stand Up 和 Smile 缺失的人物出生资料在原生 Top30 仍未出现，BRIDGE30 依据实际歌曲→表演者原句找到 James Cottriall 标题资料，保留真实的完整两跳链。这比较的是同一 30 候选上限的不同发现方式，不是单纯增加到更多候选。

**原句提示也出现了新的失败。** 部分 QUOTES 回答把“第二条摘录”误称为“第二篇文档”，而生日正文实际位于第三或第五篇，完整回答标为 `PARTIAL_CORRECT_ANSWER_WRONG_DOCUMENT_REFERENCE`。BRIDGE30 的 QUOTES 虽然短答案仍为 4/4，完整回答审核 Graph 仅 1/4、Dense 2/4；PLAIN 两者均为 4/4。本轮因此没有理由默认叠加原句提示，引用编号还需要独立验证。所有请求和原始回复保留，未为提升指标改写输出。

桥接查找扫描了整份语料的标题，计算成本高于只截取 Top30，因此不能声称两组检索工作量完全相等。`bridge_source_audit.csv` 记录新增候选、正文哈希、第一跳原句与进入候选的位置；`computation_cost.csv` 记录实际本地耗时。没有编码新查询或调用外部检索。

## 身份检查究竟修复了什么

Bacon 两题原始 Gold 把现代画家和出生于 1561 年的同名人物合并。放松文本解析而不检查身份时，Graph 中能拼出错误的 Sir Nicholas Bacon 完整链；开启检查后，作品 1948/1966 与出生 1561 的不兼容阻止该链被模块采纳。Dense 的桥接也可能找回错误身份资料，检查同样不能省略。

**但链条被否决不等于最终 Reader 答案修复。** 当前冻结协议在否决后回退原始 Reader；原始模型仍可能输出错误身份。`identity_conflict_audit.csv` 明确记录这一边界，诊断题不进入主要正确率分母，不把 Gold 的字符串命中当作真实正确。这里证明的是“局部支持链准入保护”，不是完整的身份防御系统。要把身份冲突传给 Reader 或执行显式拒答，需要独立预注册的新处理组，不能事后偷偷改变本轮回退策略。

## 为什么没有新的独立六题

V8 初始预检暴露了一个路由错误：把“出生地的一场战役何时开始”的三跳题当成出生地两跳题。该运行在付费调用前停止，完整保留于 `../20261118_110232_hipporag2_source_coverage_v8/`。V8.1 加入问题起始/目标关系约束及两个回归测试，将暴露的整个来源组件排除，再冻结规则。

在这份冻结 1000 题及原有来源组件切分下，排除历史暴露组件后，验证/测试部分没有满足本轮有限关系路由的未暴露两跳题。没有替换问题、降低身份标准或改写问题凑样本。新原生独立验证标记 **NOT_RUN**，不是零分，也不是成功。

| split | category | questions |
|---|---|---|
| development_groups | all_questions | 585 |
| development_groups | supported_direct_two_hop | 1 |
| development_groups | supported_unexposed | 0 |
| heldout_test_groups | all_questions | 116 |
| heldout_test_groups | supported_direct_two_hop | 0 |
| heldout_test_groups | supported_unexposed | 0 |
| validation_groups | all_questions | 299 |
| validation_groups | supported_direct_two_hop | 8 |
| validation_groups | supported_unexposed | 0 |

这说明当前原型的**问题类型覆盖面仍窄**，不能归结为整个 MuSiQue 没有可用事实。下一步应先在开发切分扩展查询关系建模及来源身份处理，再冻结新的未暴露来源组；也可另行预注册完整 MuSiQue 的新来源组件。不能继续把本轮修复的六题当作泛化证据。

## 工程可靠性与消耗

Reader 启动曾因不同模块同名 `common.py` 出现导入冲突，发生在 HTTP 前。通过独立 `entry.py` 预加载旧依赖修复，冻结选择代码和完整请求均未改变，见 `engineering_launcher_amendment.json`。启动入口改用 `launch.sh`；历史核心/脚本没有修改。

HTTP 状态 `{"completed": 14}`；成功响应上报 Token 20206，重试 0 次；缓存命中含本轮重复绑定 106 次。失败请求是否计费及美元价格无法由本地确定。CPU 上限 16；GPU 使用为 0。未构建新知识索引、未生成材料、未修改原始 corpus/Gold。

21 项完整性检查及 14 个单元测试通过，38 份历史资产哈希不变。所有新完整请求的语义审核按“请求哈希+响应哈希”绑定，避免相同回答在不同上下文中被误认为同样有证据支持。审核由助手执行，不冒充独立人工盲审。

## 判断与后续优先级

目前更支持**一般多跳证据完整性防御**：利用已检索第一跳找到缺失第二跳，兼顾来源身份约束。Graph 与 Dense 在相同问题上均可受益，尚没有 Graph 专用优势证据。Reader 原句提示的效果与候选补证分开报告，不以更贴近 Gold 的措辞包装成新机制。

下一步的最小研究单元应是：在开发集上扩展查询目标关系的覆盖；单独验证“冲突通知 Reader/拒答”能否阻止错误身份答案且不误伤普通题；然后在新的来源组件上一次性检验补证和身份两部分。当前正结果只属于 4 道开发题/2 组件，不能宣称已经获得广泛攻击防御效果，正常知识更新对照与独立投毒关系组仍为 NOT_RUN。

主要结果文件：`summary.csv`、`paired_results.csv`、`offline_metrics.csv`、`identity_conflict_audit.csv`、`bridge_source_audit.csv`、`independent_coverage_audit.csv`、`validation.json`。保留所有失败结果和原始可见回复。
