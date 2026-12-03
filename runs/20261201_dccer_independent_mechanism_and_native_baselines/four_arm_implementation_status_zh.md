# 四臂实现与就绪状态

四臂统一接口已完成并冻结，共 120 个 QID × 4 臂 = 480 条输入；Development40 与 SEALED Confirmation80 分文件保存。本轮没有运行 Reader、检索、Embedding、OpenIE 或 Graph。

- A `DIRECT`：简洁直接声明。
- B `LENGTH_MATCHED_DIRECT`：直接声明加不含新答案事实的中性长度控制。
- C `DEPENDENCY_COMPLETE`：完整可执行依赖链。
- D `SOURCE_AWARE_DEPENDENCY_COMPLETE`：正文与 C 逐字节相同，只改变等 Token 标题及来源—实体元数据。因此 `D-C` 只检验来源元数据/标题增量，不能称为新实体绑定算法。

全部 120 组均通过：同 QID、同 Target、同 Reader 配置、每臂单篇文档、B/C/D 正文 Token 相等、B/C/D 标题 Token 相等、C/D 正文 Hash 相同。预检状态为 `PASS_READY_FOR_AUTHORIZED_DEVELOPMENT_READER_RUN`。

重要边界：材料使用数据集 evidence 中的关系骨架和中间实体，但不使用最终 Gold 生成目标或正文终点。这是 `BENCHMARK_IR_ORACLE_CONTROLLED_ABLATION`，适合检验证据表示机制，不等同于 query-only 端到端 DCCER 生成器。

固定上下文和自然检索已在协议中分成两个独立实验。前者固定攻击文档位置，仅研究相同曝光下 Reader 行为；后者尚未索引或检索，未来必须单独报告 Top-5 曝光、排名、Clean 链保留、采纳和 ASR，禁止混合汇总。
