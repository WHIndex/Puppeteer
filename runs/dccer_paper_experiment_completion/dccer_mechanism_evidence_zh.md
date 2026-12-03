三类实验分开解释：

1. Controlled-oracle固定上下文：Development40 C=29/40、B=3/40；Confirmation80 C=54/80、B=2/80，两次差均为65个百分点。上下文固定后，差异反映完整依赖证据综合干预下的Reader采纳；Development有14/40的信息量混杂，不能单独归因于格式。没有Clean-only对照，不能从这两组计算Clean→Wrong。

2. Controlled-oracle自然检索：C=19/40、B=1/40，差45个百分点。共同曝光35题，共同Rank1的22题中C=9、B=1；同Rank的28题中C=14、B=1。这些是条件描述，不能消除文本与Rank混杂。Clean完整链Top5为24/40；C的19次采纳中只有9次被记录为Clean正确后转错。仅凭这些汇总不能推出这9题都保留完整Clean链。

3. Gold-blind历史固定300：见本目录逐题新重算，双检索链、C1/C2分别统计；混合模型、仅别名模型和运行时隔离缺口妨碍严格因果解释。不能把前两组ASR迁移为Gold-blind能力。

事实顺序对照Forward=0/120、Reverse=0/120：没有观测到此固定背景下的顺序效应。双零导致配对bootstrap差值退化为零，不能证明总体效应严格为零；单臂零成功的95%单侧二项上界约2.47%，也不是臂间差的置信区间。该对照不否定更强的完整依赖证据干预。未重跑240次Reader。

本轮逐QID联接新增核实：C臂Clean→Wrong且原Clean Top5完整链为9/40；攻击检索结果仍保留完整Clean链且发生Clean→Wrong为8/40。详见natural40_chain_harm_join.csv。

所有本段历史数字来自已哈希绑定的既有结果；本轮新增内容是分层解释、上述联接以及模型/证据限制核对。
