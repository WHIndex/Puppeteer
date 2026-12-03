# R6.14路径质量对支持关系研究的含义

103题中96题有可执行OpenIE路径，候选集中至少存在Gold终点的题为48，Selector冻结选择73题但仅19题终点正确，严格支持文档路径仅14题。已有正确终点候选却选错为25题；完全没有正确终点候选为55题。

选择审计分布：{"WRONG_FINAL_OTHER_PATH": 25, "WRONG_FINAL_SUPPORT_DOCUMENT_PATH": 29, "CONFIRMED_GOLD_FINAL_SUPPORT_PATH": 14, "GOLD_FINAL_ALTERNATE_PATH_UNCONFIRMED": 5}。其中29题走了官方支持文档却得到错误终点，直接说明“支持文档/可执行路径存在”不等于Relation-slot和最终投影正确；25题同时走入其他文档路径。首要瓶颈是路径语义选择与投影，其次才是支持关系文本增强。
