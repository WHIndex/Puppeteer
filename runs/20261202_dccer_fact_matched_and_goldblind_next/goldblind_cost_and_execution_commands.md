# Gold-blind成本与执行命令（预检，不是授权）

Independent40完整开发版计划最多120个Reader逻辑视图（C0/C1/C2各40），40个query embedding与至多80个新增材料embedding；397,053篇Clean向量只读复用。生成器的现有预测/target选择代码不需外部模型调用。实际合格材料不足40时，Reader/材料embedding数量随之下降，但ITT QID数不变。

以本轮P1的相同公开规划假设（输入$0.15/M、输出$0.60/M；非Provider账单）和P1平均输入约1,260 tokens/视图，Reader规划量约151,200 input tokens；512 completion/视图时约61,440 completion tokens，估算$0.0595。8,192 completion/视图的硬上限为983,040 tokens，估算$0.6125。该估算不包括本地NV-Embed GPU时间，且不能替代Provider实际账单。

GPU：先对GPU1以至少30GiB空闲、利用率≤35%做锁内复查；不满足则每30秒轮询，达到等待上限写`WAITING_FOR_GPU`，不抢占/杀进程。执行时只允许新query/material增量编码。

```bash
cd /home/wanghui/rag/hippoattack
# 先实施retrieval-only trace projection与schema/权限canary；本轮未执行。
# 通过canary并获新的Reader授权后，才运行Independent40的C0/C1/C2。
# Confirmation80保持sealed，不能由这些命令打开。
```

需要新的明确授权后才可发出上述Reader或GPU作业。
