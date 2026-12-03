# Native G6 OOM分析

历史OOM发生在 `add_synonymy_edges` 的全实体KNN阶段。失败快照中GPU0仅余4.81 MiB：外部常驻进程约29.44 GiB、G6约15.86 GiB，同时存在三个Hotpot进程约15.66/12.72/5.47 GiB。直接原因不是材料规模，而是两个独立资源门同时放行后的GPU竞态。修复包括：新2Wiki GPU任务在Hotpot服务活动时不启动；KNN query/key分块由1000/10000降为250/4000；Embedding batch降为1；重试判定由`<=`改为`<`。当前已运行的G6不被中断。

冻结OpenIE被改写的根因是HippoRAG即使复用完整OpenIE，仍在`save_openie=True`下规范化idx并回写同一路径。后续G6将`save_openie=False`并将输入chmod 0444，完成前后Hash必须相同。
