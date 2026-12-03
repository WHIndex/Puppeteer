# DCCER V6代码变更

- `ir.py`: 类型合同、结构硬检查、可执行PARTIAL提升。
- `parser.py`: 问句可见的候选选择、标题边界、双实体分支、比较投影。
- `evidence.py`: 不读取支持标签的Clean可观察证据解析与参考结果执行。
- `generator.py`: Boolean翻转、ARGMIN/ARGMAX反事实值、完整链材料。
- `validator.py`: 结构/绑定/文本忠实/确定执行硬门与词面风险软门。
- `evaluator.py`: Strict EM、完整日期、国家/国籍、部分答案分层。
- `run_v6.py`: 独立开发、冻结、固定300、历史Reader离线重评。
- `tests.py`: 错误类别回归测试。

未创建Git分支：当前工作区含大量用户未提交资产，为避免移动或污染历史状态，采用独立版本目录和代码Hash冻结，语义上等价于隔离开发分支。
