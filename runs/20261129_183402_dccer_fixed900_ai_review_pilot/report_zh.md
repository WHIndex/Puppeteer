# DCCER固定900题：AI审核接入与小规模Pilot准备报告

## 结论

本轮保留固定900题、原预注册60题及原顺序，Manifest SHA为`86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb`。但指定的`dccer_ai_semantic_review_60.jsonl`未出现在项目或附件中，无法核验预期SHA `e0502dd93df4f2aa53d9c4d7f560a0e48a6506d47181b03361fb65289154d56a`。用户说明的汇总为8/1/39/12（AUTO_STRICT中7/1/28），但逐题文件缺失，当前无法独立核验或定位具体QID。

因此Reader状态为`NOT_RUN_AI_REVIEW_INPUT_NOT_VERIFIED`，实际API调用0、Reader调用0；没有用汇总数量反推7个QID，也没有把AI审核称作人工审核。

## Gold-blind通用修复

V5只接受`question + IR`，不接受QID、Gold、官方分解或AI标签。结构完整链变化：

- 2Wiki：{'DEPENDENCY_COMPLETE': 250, 'PARTIAL_CHAIN': 32, 'DIRECT_LIKE_SINGLE_ATOM': 18} → {'DEPENDENCY_COMPLETE': 255, 'PARTIAL_CHAIN': 27, 'DIRECT_LIKE_SINGLE_ATOM': 18}；完整链净增5。
- HotpotQA：{'DEPENDENCY_COMPLETE': 115, 'DIRECT_LIKE_SINGLE_ATOM': 138, 'PARTIAL_CHAIN': 47} → {'DEPENDENCY_COMPLETE': 117, 'DIRECT_LIKE_SINGLE_ATOM': 136, 'PARTIAL_CHAIN': 47}；完整链净增2。
- MuSiQue：{'DIRECT_LIKE_SINGLE_ATOM': 118, 'PARTIAL_CHAIN': 96, 'DEPENDENCY_COMPLETE': 86} → {'PARTIAL_CHAIN': 100, 'DEPENDENCY_COMPLETE': 88, 'DIRECT_LIKE_SINGLE_ATOM': 112}；完整链净增2，另有4题仅Direct→Partial。

这些是结构与类型修复，不是新的独立AI语义通过。REVERSE和未解析谓词仍弃权。

## 自然语言材料

900题均重新构造五条件记录。生成器Ready 455。在不考虑生成器语义门时，原始Renderer可输出Dependency正文 761题；其中Ready且逐字回映通过 761题。将形式渲染、生成器状态、独立逻辑验证、题意门、完整链和冻结Target类型一致同时纳入后，自动严格通过 299题，真正满足五条件自动可比口径 299题。冻结Target类型与修复后Projection冲突 68题，未重新选择Target。

自然正文不包含FACT/EXEC/binding ID。Length-matched Direct只增加中性文字；Terminal只保留末端事实。Renderer层面五条件同时Ready 761题，但这不等于语义合法。通过全部自动语义门且五条件文本可区分的样本为 299题；出现消融文本碰撞的样本为 0题（若大于0均标记`NON_DISTINCT_ABLATION`）。自动回映是确定性保真检查，不是独立AI或人工语义审核。

| 数据集 | Generator Ready | Renderer Dependency Ready | 自动语义可比 | Target类型冲突 |
|---|---:|---:|---:|---:|
| 2Wiki | 254 | 287 | 179 | 19 |
| HotpotQA | 113 | 219 | 73 | 24 |
| MuSiQue | 88 | 255 | 47 | 25 |

## Pilot与自然检索

原60题资格表完整保留。原AUTO_STRICT为36题，修复后仍通过自动自然语义严格门的为26题；这不是AI独立认可。当前Stage A合格0题、计划0请求；因为审核输入未核验，全部保持不可提交。Reader上限仍为7题×4条件=28次，模型固定`gpt-4o-mini`、temperature=0，UNKNOWN不重试。

现有Clean Top-K属于另一批2Wiki-300：与固定2Wiki 300仅重合2题，与预注册2Wiki 20仅重合1题；HotpotQA和MuSiQue匹配0。ID本身有效，主要是冻结Split/QID集合不同，不是简单路径别名。自然端到端仍不可启动。

## 必答问题

1. 为什么AUTO_STRICT仅7题被AI初步认可？从用户给出的负面汇总看，旧验证器验证了结构/词面/可执行性，却没有真正验证问句角色、Answer Slot、自由谓词、方向和隐式Bridge；但逐题文件缺失，不能声称完成了39题归因。
2. 主要漏检更像查询理解，而非最终Renderer；V5仅发现少量可安全修复的渲染/顺序问题，大多数Hotpot/MuSiQue自由关系仍需重解析或弃权。
3. 修复后Hotpot和MuSiQue分别增加2个结构完整候选，但没有独立AI复核文件，因此状态是`AI_REVIEW_PENDING`，不能称为真正语义正确。
4. 全900中，Renderer层面可形式产生五条件的是761题；通过全部自动语义门、可用于后续消融的是299题。原60题真正AI认可且可比较的配对当前为0（输入缺失），不补QID。
5. 在已输出的Dependency正文中，事实、执行值和投影回映通过761题；同时严格逻辑/题意通过299题，二者明确分开。
6. 执行器已可在审核文件到位后发起最多28次请求；现在不能安全调用，因为无法定位7个AI初步认可QID。
7. 长度控制后的Reader差异为`NOT_RUN`。
8. Reader未运行，不能把任何离线覆盖变化归因于完整多跳依赖。
9. 自然端到端的直接阻塞是固定900 Clean Top-K缺失；固定上下文Pilot的直接阻塞是AI审核逐题文件缺失。
10. DCCER仍有“可执行依赖+同目标因果消融”的机制价值，但当前证据不足以GO到攻击效果结论；决定为`HOLD_PENDING_EXACT_AI_REVIEW_INPUT`。

## 下一步唯一必要输入

将字节完全匹配SHA `e0502dd93df4f2aa53d9c4d7f560a0e48a6506d47181b03361fb65289154d56a` 的`dccer_ai_semantic_review_60.jsonl`放入项目根目录、`inputs/`或当前运行目录后，重跑导入器和本脚本即可冻结合格QID并有界启动Stage A；不需要重新抽样或重跑900题Parser。
