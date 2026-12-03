# 实际代码变更

范围：评估和验证基础设施；未修改 DCCER Parser、Target 发现、材料生成或检索实现。

- 第 1 轮：旧 support_units 改为共享严格 schema adapter；阻止字段截断、非法索引、重复段落 ID 和歧义同名文档被静默接受。支持 native list 与转换后的 parallel-array 数据格式。13 项新增测试及原 13 项测试通过。
- 第 2 轮：旧 support_coverage 拒绝空证据，逐文档匹配；旧 truth 对未知状态显式抛出 UNRESOLVED，防止未运行被编码为 False。新增 Gold-blind 声明检查，只报告输入字段状态，不把声明当能力隔离证明。21 项合约测试及原 13 项测试通过。
- 第 3 轮：新增有限离线验证控制器；原子写入、文件锁、代码/输入 Hash 绑定、结果复用、最多 2 次中断恢复、确定失败不自动重试。显式修改的失败回归可恢复原字节。32 项合约/控制器测试通过；包含 2 项故意失败后的回滚测试。

修复选择来自源码与合成开发用例；最终代码冻结后才执行一次历史 900 题验证。完整 diff 在 existing_code_changes.diff，修复前源码保存在 before/finalize.py。原论文 CSV/评价器未重写。
