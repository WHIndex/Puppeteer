# V7.1候选研究决策（本轮不执行）

## 候选一（优先）：证据Span驱动的实体边界与关系候选解析

- 问题组件：V6.2人物正则、有限country/关系模板、V6.2.1标题规范化之间串联失配。
- 实际影响：R2 17题 + R3 44题，另有2题provenance缺失，共63题可观察工程缺口。
- 通用证据：这些题的完整标注链在允许访问的Clean context中事后均可见；失败集中于相同代码门禁，而非单一QID。
- 目标：提高严格Reference Coverage，同时以“每条边证据Span+唯一规范实体”为硬条件维持Precision。
- 威胁模型：不改变；只读Question与Clean可见文档，不读Gold、support标签或Reader输出。
- 资源：无需新Embedding/OpenIE/API，可复用现有397,053篇Dense索引；离线文本解析即可。
- 风险：宽化country识别会把“工作于France”误当国籍；成功集已经发现6/95条链有边冲突，故不能采用“任一国家名”回退。
- 验证：在独立开发QID冻结规则；对候选边做盲法证据审计，报告Precision/Coverage/Ambiguity；再在未用于规则设计的固定QID上只读评价。
- 最小Reader预算：先不调用Reader。若Reference边级Precision下界合格，抽取10个新恢复+10个原成功+10个拒绝，共30题；每题V7/V7.1同Target配对，60次Reader。
- 否证处理：若边级Precision下降或恢复主要来自模糊country推断，放弃该扩展并保留V7严格拒绝。

## 候选二：Gold-blind IR Anchor/复合亲属结构校验

- 问题组件：3题Anchor夹带问句尾部/前缀，3题`family_relation`、`duration`或`mother_in_law`结构不适配。
- 实际影响：6题；收益远小于候选一，但可解决结构性错误。
- 方法：只根据Question span、变量类型和关系DAG做解析一致性验证；无法通过则继续拒绝，不制造变量。
- 资源/威胁模型：无需API或新索引，不改变威胁模型。
- 风险：把自然语言亲属关系过度展开为错误链。
- 验证：独立开发集的Anchor span准确率和Atom方向准确率；最多对5个独立恢复案例做10次配对Reader。
- 否证处理：无法稳定区分母亲与岳母/婆婆等关系时，保持UNSUPPORTED。

## 推荐

优先候选一，但必须做“Precision优先”的证据Span/实体唯一性验证。观察到的可修复上限是63题，不是已实现收益，也不能据此宣称ASR会达到某个百分比。候选二只作为后续小范围结构修复。
