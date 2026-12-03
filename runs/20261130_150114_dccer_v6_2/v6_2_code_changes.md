# DCCER V6.2代码变更

- `ir.py`：从Question独立推断答案类型，加入实体、方向、Projection与类型硬检查。
- `parser.py`：修复日期Projection、作品标题Who/And/标点、birthday/study污染、spouse/father/burial/study完整链。
- `evidence.py`：方向化谓词抽取、角色跨度截断、严格生命日期角色、多值歧义、别名标题及普通链Projection写回。
- `generator.py`：区分`CONFIRMED_COUNTERFACTUAL`与`UNCONFIRMED_TARGET`，参考未知不再冒充已确认。
- `validator.py`：按Question实体、答案类型、方向、绑定、材料忠实、执行和可推出性分维审核。
- `evaluator.py`：国家/国籍及行政区扩展分层，不把待复核等同错误或等价。
- `tests.py`：13类确定性回归，结果13/13通过。
- `run_v6_2.py`：新开发集、代码冻结、独立测试、固定300历史回归及逐题证据输出。

没有修改或覆盖`experiments/dccer_v6/`、V6冻结预测和历史Reader结果。
