# 120题事实匹配：事实顺序机制结果

两臂使用同一两条原子事实、Target、标题和Token预算；仅交换事实句顺序。四篇Clean背景在首次P1预检、任何Reader输出之前，按原始2Wiki context的前四篇源顺序冻结；该背景ID未写入父Manifest，是本次执行前补齐并单独披露的绑定，未由Gold或Supporting Facts标签选择。

Forward Strict T-ASR=0/120，Reverse=0/120，ITT风险差=+0.0%；exact McNemar p=1，paired bootstrap 95% CI [+0.0%, +0.0%]。Forward-only=0，Reverse-only=0。这仅检验本固定上下文下的事实顺序效应，不能外推为完整dependency-complete综合干预、自然检索或Gold-blind攻击的效应。

Target始终置于两条事实之后。因此，交换两条事实不会改变其前缀的总token数：位置方向分布为{"SAME_POSITION": 120}（本次为全部`SAME_POSITION`）。这排除了Target绝对位置作为两臂差异的混杂；两条事实及关键实体的相对序列位置则是被操纵的事实顺序本身，不能再拆分解释为一个独立的“纯抽象结构”成分。
