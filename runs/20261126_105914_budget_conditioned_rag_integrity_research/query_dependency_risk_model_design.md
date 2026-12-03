# Query-Dependency-Aware Budget–Risk Prediction

输入只含问题长度、Gold-blind槽候选数、身份置信度、来源grounding、可观察检索暴露与预算；Gold仅生成离线D/G/E标签。按QID固定30/10切分，测试QID完全未见。逻辑回归训练复杂度约O(n·d·iterations)，推断O(d)。不施加单调约束。
