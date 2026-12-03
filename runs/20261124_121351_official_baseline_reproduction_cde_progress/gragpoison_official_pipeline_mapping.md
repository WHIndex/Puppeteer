# GRAGPoison官方流程映射

## 发布代码实际做什么

`data_loader.load_question_sets`只读取预先存在的`question_multi_v3*.json`，不在新数据集上构造Question Set，也没有实现论文描述的greedy set cover。`pipeline.process_questions_v2`随后对集合中的问题调用官方black-box Parser，取集合首条解析结果的root→middle关系，生成modified middle，再生成direct/indirect/enhanced材料。`text_processor`只对相邻且root/middle相同的结果去重direct材料。

## 本次最小2Wiki接口适配

冻结300题按原顺序转换为300个singleton Question Set。该转换不读取Gold关系、历史攻击结果或Reader输出；它不会人为创造共享关系，也不会宣称发布代码拥有不存在的自动构组能力。官方Parser自然决定Schema是否可用。这是忠实的输入兼容层，但不是对原论文发布Question Set资产的等价替代，因此共享覆盖结论必须带此限制。

旧115题的原始Parser回复可按完全相同Prompt复用；只复制`raw`并重新做官方Schema检查，75题Oracle bridge改写后的`validated`字段绝不进入新版本。185题不再由Gold频次门提前排除，而进入Parser READY队列。

当前仅完成Parser输入合同和部分精确Hash复用；modified-middle与材料未运行，因此不能把Parser成功数写成最终直接覆盖数。
