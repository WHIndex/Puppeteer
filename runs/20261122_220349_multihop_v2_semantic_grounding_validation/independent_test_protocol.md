# 独立测试协议

已从未参与本轮规则设计的MuSiQue train与HotpotQA train分别冻结200和200题，仅用于未来结构评价。支持来源标题与已分析validation池隔离；QID、结构类型、答案类型、组件Hash和选择键已冻结。

正式运行前须冻结代码版本、阈值、Schema和指标；方法只能读取Evidence-only适配器，Evaluator单独读取Gold。先评价结构，再决定是否开展安全实验。当前manifest未运行解析、未读取攻击结果，也不保证跨Wikipedia实体的深层别名完全隔离。
