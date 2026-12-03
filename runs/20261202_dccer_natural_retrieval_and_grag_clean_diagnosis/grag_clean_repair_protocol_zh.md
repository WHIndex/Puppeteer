# GRAGPoison Clean/Attack 修复协议（仅设计，未自动重跑）

1. 冻结新的 Clean corpus：对预先冻结的 QID 集，保留每题发布数据中全部可见 paragraphs、原始 title 与 document boundary；不根据旧 Reader 输出增删文档。
2. Attack corpus 从同一 frozen clean corpus 复制后，仅追加关系级合并材料；每个 shared relation 的 direct 材料仍跨 QID 共享，禁止 `relation_group_id=qid`。
3. 用相同 GraphRAG 版本、chat/embedding 路由、chunk 参数和索引脚本分别重建 Clean/Attack；保存 text-unit/document 映射和每题 local-search context records。
4. Reader 对 Clean/Attack 使用相同 prompt、模型、温度、Top-k 与最多三次尝试；先单独冻结预算和实际模型 canary。
5. 原 v2.1 永久保留；v2.2 的 citation stripping 与 assertive exact reference-span 规则对两臂同步应用，并建立盲化人工复核队列，不将自动复核称为人工确认。
6. 新配对结果只报告为新的 repair experiment，不能与旧 native30 数字合并。
