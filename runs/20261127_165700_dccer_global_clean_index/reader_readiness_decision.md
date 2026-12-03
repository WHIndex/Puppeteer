# Reader就绪决定

状态：`NOT_READY_FOR_READER`。

原因：全局Embedding与OpenIE仍在运行，Graph/Dense TEST200冻结轨迹、GoldFactComplete@5/@10及Recovery V3合法依赖恢复率尚未产出。本轮Reader调用保持0。后处理服务会在依赖完成后自动生成这些指标，但不会自动启动Reader。
