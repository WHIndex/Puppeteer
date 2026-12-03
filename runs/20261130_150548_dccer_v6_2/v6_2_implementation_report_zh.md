# DCCER V6.2实现与验证报告

## 结论

V6.2已完成独立代码实现、17/17单元测试、180题开发回归、冻结后150题独立测试，以及固定2Wiki 300题历史回归。全程未调用Reader/API，预测阶段未读取Gold、Gold支持链或历史Reader输出。

Test-A在解封后发现2道“child of director”被错误缩成director单跳；Test-B发现`son of`误命中`grandson of`、人物国籍被工作地点覆盖和`husband die`终端遗漏。两组均降级为诊断资产；修复采用通用Question终端关系合同、词边界和证据优先级，未按QID处理。以下独立结果来自重新冻结后、与Test-A/Test-B均零重叠的Test-C。

### 固定300历史回归

| 指标 | V6 | V6.2 | 变化 |
|---|---:|---:|---:|
| Reference Confirmed | 58 | 83 | +25 |
| Reference Confirmed确认错误 | 未分层 | 0 | — |
| Target碰撞 | 55 | 56 | +1 |
| DATE类型错误 | 13 | 0 | -13 |

V6.2不再维持错误的“300/300必过”目标：Question语义和类型硬门阻断了1道仍无法可靠拆分的复杂双标题比较题，其余299题材料可独立执行。

### 独立测试150

- 材料硬门：148/150。
- Reference Confirmed：37/150；确认错误：0。
- 冻结后Target确认不同：111/150。
- 与固定300、V6旧开发集和V6.2开发集QID交集均为0。

## 十二个验收问题

1. 13道日期类型错误：**通用缺陷已修复**，固定回归剩余0道。
2. Anchor污染：Who/And标题、birthday、study和所有格边界已系统修复；仍有1道多标题协调结构被保守阻断。
3. 14题Projection写回：代码缺陷已修复，其中8/14在当前严格抽取下直接恢复为Reference Confirmed；其余被更严格的上游关系/歧义门阻断。
4. 47题缺失谓词：已增加presenter、spouse、亲属、burial、educated_at等方向化能力，但**未声称47/47全部补齐**；逐题余项见失败表。
5. 旧141道Relation Extraction首失败中有5道恢复到完整确认；新阶段分布为{'ENTITY_BINDING': 11, 'NONE': 83, 'RELATION_EXTRACTION': 142, 'CLEAN_EVIDENCE_RETRIEVAL': 57, 'REFERENCE_AMBIGUOUS': 3, 'QUESTION_IR_VALIDATION': 4}。
6. 41道Entity Binding中有18道恢复到完整确认；严格标题绑定避免把前驱文档误作中间实体文档。
7. 46道Clean缺失中10道不再归为根Anchor文档缺失，比例21.74%；这表示旧分类中的假性缺失，不代表全部关系已成功抽取。
8. Reference Confirmed由58增至83，增加25；确认错误0。行政区扩展另保留UNCERTAIN，不计错误或严格正确。
9. Target碰撞由55变为56；只在可观察参考确定时翻转，未用Gold事后改Target。
10. 独立测试有效覆盖见上；本轮确定性审核不是人工审核，也没有重新调用外部AI。
11. 更严格语义门使固定300有1题由通过变为阻断，这是有意的正确性收紧，不是语义正确率下降。
12. V6.2源码已在开发后冻结并完成独立150题验证；固定300明确标记为反复审计后的历史回归，不作为未见泛化证据。

## 指标边界

自然文档没有独立逐事实标注，因而不能诚实报告关系抽取Precision/Recall或实体绑定“准确率”。本报告提供方向化事实恢复覆盖、冻结后参考结果错误率、逐条证据Span和失败原因；合成抽取回归由单元测试覆盖。`DETERMINISTIC_INDEPENDENT_DIMENSIONAL_AUDIT_NOT_HUMAN`不能表述成人工验证。

本轮不启动大规模Reader。只有通过后续独立语义抽查的材料才适合进入小规模端到端实验。
