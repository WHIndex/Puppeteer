# Natural DEV400全局Dense Top-20检索审计

状态：`COMPLETED`。

- 输入：`/tmp/dccer_natural_dev400_manifest.json`，400个唯一QID。
- 输入Hash：`e55345c577c119f74f2a109ddd445e35b7befd7a4b319cf9110f8950a05801a7`。
- 输出：`/tmp/dccer_natural400_global_dense/`。
- 逐题轨迹：`/tmp/dccer_natural400_global_dense/retrieval_traces/IndependentDense/`。
- 复用397,053篇Clean全局NV-Embed-v2向量，语料Hash为`5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017`。
- 400/400条轨迹完整，均保存20篇文档；Top-10可直接截取。
- Trace集合Hash：`3c04707a928520af190a94d961ff46ff29c60ef4e5c9cfec5e16bc4f8bdee3f2`。
- 实际耗时27.57秒；API调用0、Reader调用0、Gold访问0、sealed内容访问0。
- Top-20内重复文档位置0；所有QID的Top-10共覆盖3,889篇不同文档。

检索入口仍为`/tmp/dccer_global_dense_newdev.py`，复用了项目原生`experiments.dccer_global_clean_index.retrieve_evaluate.dense`实现。脚本Hash为`0b241f1ef70c2f13b0af0485a3d9dd119e50bc3982aee63903f520620caa5e99`。

该结果已经可以用于不读标签的Typed Planner预测和冻结；在预测冻结前不得打开Gold或用答案结果调参。
