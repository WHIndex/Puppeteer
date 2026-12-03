# 最终复核

正式交付目录为本目录。report_zh.md 与全部冻结配置保持不变。

- [最终校验](final_verification.json)：原始输入、核心代码、冻结产物哈希复核通过。
- [独立冻结复算](independent_freeze_check.json)：24题顺序可重建，与初次产生完整清单的失败尝试完全相同，没有因Gold缺陷换题。
- [独立入口检查](entrypoint_validation.json)：单题计划实际运行成功；--execute和未冻结qid均明确拒绝，日志在entry_checks下。
- 技术校验通过与数据资格分开：24题文档映射完整，23题支持句子下标有效，1题保留原始错误标签待核验。
- 实际API、推理、新索引、QA均为0；实验效果not_run。

本轮结论CONDITIONAL：先解决预算、材料来源资格、异常Gold句子与有限原生runner接线，再考虑启动新的原生Clean测量。
