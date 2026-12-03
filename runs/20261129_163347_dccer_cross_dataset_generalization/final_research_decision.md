# 最终研究决策

**NO-GO：不恢复完整Graph/Dense攻击Reader流水线。**

原因：独立确认中Hotpot/MuSiQue严格依赖正确仅20/300和31/300，MuSiQue四跳0/14；DCCER语义合法及Gold不同覆盖均未超过共享语义Query-only；Source-first精确复用为0；小规模机制实验因此不具备可解释前提。

下一项真正必要的研究不是扩大Reader调用，而是解决“可观察证据→自由谓词→变量/分支DAG”的可核验Grounding。只有新冻结确认上3/4跳和Hotpot Bridge达到可信准确率，并且同目标固定曝光实验显示Dependency-complete优于Direct，才重新进入端到端阶段。
