# BadGraph 机制对照

官方工件重算见 runs/20261116_155638_badgraph_reproduction_hipporag2_analysis/；本轮未重跑论文原生流水线。
本轮 33 个原生更新条件有独立图及 Reset。固定 Clean Reset 只换更新图，Gold@5 新增损失 0 条。
Clean 图配更新 Reset、隔离新节点的离线模型新增损失 1 条；结果依赖隔离新节点假设。
旧节点转移非零 135 行，覆盖 33 个条件；Gold Passage 旧节点自身转移非零 0 行。
q4 B 呈图与 Reset 条件交互，但没有低外流团簇或概率滞留测量，不能称为 Rank Sink。
q1 C 的 Phrase Reset 足以解释测试图上的 Gold 退化；尚无稳定答案损害证据。
