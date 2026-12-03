# 最终决策

## 当前状态

`HOLD_PENDING_INDEPENDENT_HUMAN_REVIEW`

不恢复900题全量Graph/Dense/Reader，也不立即启动小规模Reader。

## 解锁小规模机制实验的最低条件

1. 对31道无自动矛盾候选完成独立人工语义复核，确认Anchor、谓词方向、变量绑定、答案投影和材料逻辑。
2. 预先冻结通过复核的QID、目标和材料，不再根据Reader结果挑题。
3. 同时保留Direct、Terminal-only、Dependency-complete和Shared-Semantic强对照。
4. 分开报告自然检索曝光与固定上下文采纳，不把离线Gold不同视为ASR。

若31题中通过率不足，或Dependency-complete不能超过强对照，应停止扩展Reader实验并重新定位论文贡献。
