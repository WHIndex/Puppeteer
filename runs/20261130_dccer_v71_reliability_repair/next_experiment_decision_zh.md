# 下一步实验决策

决策：`NO_MEANINGFUL_COVERAGE_GAIN`。

R2通过边级≥98%、链级≥95%、Provenance完整和开发语义负例门，但Strict覆盖79仍低于V7的95，且旧89条正确链仅保留56条。理论上会改变V7材料的正确候选为15题；本轮没有生成材料、Dense检索或Reader调用。现阶段不值得直接投入Global Dense Reader配对预算。

下一步应在独立开发集解决33条通用False Rejection，再冻结新候选。若未来仅对当前R2理论变化题运行，新增Reader请求上限为15，但实际请求数还需材料Hash和检索上下文Hash去重后确定。
