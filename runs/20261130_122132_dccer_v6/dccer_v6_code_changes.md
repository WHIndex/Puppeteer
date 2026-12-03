# DCCER V6代码变更

- `ir.py`：类型化Anchor/Variable/Relation/Projection合同与结构硬检查。
- `parser.py`：Gold-blind候选选择、标题边界、所有格链、双实体分支和比较投影修复。
- `evidence.py`：不读取支持标签的Clean可观察证据解析与参考结果执行。
- `generator.py`：关系链、Boolean翻转、ARGMIN/ARGMAX反事实值和完整链材料。
- `validator.py`：结构/类型/绑定/文本忠实/执行硬门；词面、Anchor和合成命名软风险。
- `evaluator.py`：Strict EM、完整日期、国家/国籍和部分答案分层。
- `run_v6.py`：独立开发、算法冻结、预测先冻结后Gold审计、历史Reader离线重评。
- `tests.py`：14项错误类别回归测试。
- `pilot.py`：独立开发集TF-IDF功能烟雾测试、精确Prompt复用、实际模型核验和有界恢复。
- `finalize.py`：只读汇总、证据层级报告和最终校验元数据。

未创建Git分支：当前工作区含大量用户未提交资产。为避免移动或污染历史状态，采用独立版本目录和`v6_algorithm_freeze.json`逐文件Hash冻结。核心算法在固定300运行前冻结；后续Pilot/报告代码不改变冻结预测。
