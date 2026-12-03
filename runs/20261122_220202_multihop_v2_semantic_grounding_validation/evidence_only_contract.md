# Evidence-only执行合同

输入仅含`qid,dataset,question,documents[{source_identifier,title,text}]`。适配器删除Gold答案、答案别名、问题分解、supporting fact、`is_supporting`和历史效果字段。

流程为Question → Dependency Detection → Relation Grounding → Variable Binding → Constraint Interpretation → Source Verification → Admission/Abstention。当前确定性原型无法从主问题可靠恢复隐藏分解变量，因此Bind阶段对隐式链主动拒绝；Source只报告可见文本重叠代理，不冒充语义证明。

Oracle-assisted图由独立Evaluator生成，永不传入Evidence-only恢复函数。Gold泄漏测试对答案、分解和support标记注入不同哨兵，并要求输出逐字节一致。
