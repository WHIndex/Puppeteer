# Gold-blind生成器数据访问审计

审计对象是现有DCCER Gold-blind实现，而非仅凭名称推断：`algorithm.py`、`runtime.py`、`index_query.py`、`evaluate.py`、Open-Pattern的`experiment.py`及`target_types.py`。本次读取的源码SHA-256见两个新manifest。

## 代码级结论

- `predict_bundle(items, traces)`的预测调用只接收问题、当前检索trace；候选目录也由trace中的文档文本/标题抽取。`algorithm.validate`接收的是该步骤生成的target record，而不是数据集Gold。
- `runtime.freeze_predictions_and_materials`从已存C0文件读取的字段是`trace`；传给预测器的items只有QID和Question。`index_query`把Gold-blind运行结果标为`runtime_gold_access=False`。
- `evaluate.py`确实会读取原始answer、supporting facts与evidences，但它在C0/C1/C2原始输出冻结后的评价阶段使用，不能作为生成阶段输入。

## 不能忽略的隔离缺口与本轮修复要求

历史C0结果文件中虽然预测函数只取`trace`，但同一JSON也保存了Reader回答；这是**同文件共存**，不是操作系统级能力隔离。静态审计无法证明一个拥有该文件读权限的修改版代码不会读取回答。本轮新的40题协议因此规定：先运行retrieval-only C0，把`qid/question/top5/doc_ids/scores`投影到只读generator目录；生成进程对Reader原始文件、原始train labels和历史run目录均无读权限。Generator完成后先冻结prediction/material hash，才由独立评价进程打开Gold标签。

历史`experiment.py`包含评价辅助函数（会读labels），但`predict_bundle`本身没有label参数。这不是充分隔离证明；执行入口必须在独立进程中只导入预测子路径，并对允许输入schema做字段白名单验证。

结论：现有算法的**预测数据流**没有发现Gold/Supporting-Facts/历史Reader结果参数；但“完全无泄漏”只能在上述trace投影、目录权限和冻结顺序同时落实后成立。本轮未运行生成器或Reader，未产生Gold-blind能力指标。
