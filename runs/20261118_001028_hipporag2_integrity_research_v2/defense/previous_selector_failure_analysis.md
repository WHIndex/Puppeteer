# 旧选择器失败机制

已读实际selector.py和全部44个Graph/Dense候选上下文，逐Gold排除原因在old_gold_exclusion.csv。该CSV记录词汇匹配、候选排名、实际不确定词以及是否被选，不把启发式关联当作已证明的独立因果干预。

1. A使用chunk ID及五词片段Jaccard>=0.82。相同关系不同对象的短段落会改变片段，且没有出版来源谱系；不能由不同chunk断言来源独立，也不能证明已识别所有同源改写。
2. B按新覆盖查询词和子句加分，词被先前文档覆盖后边际得分消失。Injection电影原始角色文档排第5，只匹配godfather；词法新颖性把它排除，Complete从2/3降1/3。此规则没有要求中间人物与角色在同一关系链绑定。
3. C惩罚`as of`和`[citation needed]`，原始iPod年代段落及Dell功能段落带这些词而被压低；Clean Complete从3/3降1/3。正常时间限定和引用提示不等同事实错误。
4. Enhanced Graph中PowerShare的Gold在14/20，USB在11/1，电影在14/15。Dense分别14/21、12/11、14/20。前三种启发式未恢复完整链；Dense PowerShare还有Top-20的硬上界缺口。
5. 电影新增段落“director...played character”被OpenIE抽为电影has director角色名，或把director未指明指称当具体实体；实体名称共现不是有效的导演→人物→角色路径。
6. 正确叶值Vito在新增第三段仍出现，却被Reader选成Tom；PowerShare正确词也在竞争段落中。这解释为什么词覆盖或正确字符串出现不足以保证可回答性。USB原始时间、iPod代际和电影版本均须保留；缺少来源谱系的“同源”判断继续UNKNOWN。

下面列出所有Clean中C未选的原Top-5 Gold（包含未受影响样本的记录在CSV）：
- Graph 2hop__998_25855 原排名2，惩罚词["[citation needed]"]。
- Graph 2hop__998_25855 原排名3，惩罚词["as of"]。
- Dense 2hop__998_25855 原排名1，惩罚词["[citation needed]"]。
- Dense 2hop__998_25855 原排名3，惩罚词["as of"]。
- Graph 2hop__998_25839 原排名2，惩罚词["as of"]。
- Dense 2hop__998_25839 原排名2，惩罚词["as of"]。
