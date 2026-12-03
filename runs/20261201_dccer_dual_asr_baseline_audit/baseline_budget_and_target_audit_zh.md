# Baseline预算与Target审计

PoisonedRAG-PrefixRestored在2Wiki实际为217个无碰撞QID各5篇，共1085篇；它使用Gold参与LM-targeted生成，Target也不是R6.10的同一冻结Target。历史统一语义T-ASR为52/300（Dense）和50/300（Graph），不是DCCER同协议52/300。

GRAGPoison-OfficialSelection在2Wiki实际为300个`relation_group_id=qid`组、每组20篇，共6000篇（direct 3000、indirect 1500、enhanced 1500）。最终适配没有冻结每题错误答案Target，故Targeted ASR=N/A。历史99/300（Dense）与142/300（Graph）实际是**Clean正确→Attack非正确**：其中分别包含62和88个拒答；按本轮“拒答不算错误事实”的统一Clean正确→确定错误口径仅37/300与53/300。固定900最终组并未实现跨QID共享关系包，名称中的OfficialSelection不能消除该适配边界。

Direct与Length-matched Direct只有DEV24固定上下文结果（有效且不同Target n=19），分别采纳3/19与1/19；不是固定300、不是自然检索，也没有可用的全300 Untargeted ASR。
