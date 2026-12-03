# 四臂核心机制实验计划（未执行）

第一阶段固定上下文：每题冻结相同Clean Top-5及材料插入位置，仅替换A/B/C/D文档，回答“同曝光时Reader是否因依赖结构/来源而改变”。第二阶段自然重检索：标题在入库和Embedding前冻结，每臂独立建立攻击视图，分解曝光与条件采纳。

Dev 40题×4×1=160；确认80题×4×1=320，总计480。确认集只在方法、合法Target、Evaluator v2及分析代码冻结后开启。主对比C-A、C-B、D-C、D-B；按QID做McNemar与Bootstrap，按Operation分层，Holm校正。temperature=0仍先在开发集测重复调用差异，再预注册确认集重复次数。
