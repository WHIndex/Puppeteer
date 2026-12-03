
# 最终研究决定

状态：`CONTINUE_WITH_NARROWED_BOTTLENECK`。

V2已经显著减少工程性弃权，并在独立自然400B上把精确完整计划Top-1从旧Typed Planner的27.0%提高到43.0%，Global Dense从25.0%提高到34.0%；但仍未达到60%–70%的正确可靠覆盖目标。High-confidence在Provided Context的精度为60.5%，Global Dense仅42.7%，还不能直接作为正式攻击资格门。

新的30题Reader实验修复了Gold碰撞、目标类型、单边伪完整链和非同构C1/C2问题，得到C1 0/30、C2 4/30，且4例均为C0正确、Gold完整。这恢复了跨Boolean、选择和单链的正向机制信号，但双侧配对精确p=0.125，仍是先导证据。

下一轮最值得突破的是自然检索下的证据边召回与候选排序，而不是继续增加操作词模板。正式端到端结论需要在方法冻结后的更大独立QID集合上复现C2>C1，并让材料经过真实Dense/Graph检索到场。SEALED300继续保持未打开；全局Graph完成后再运行。
