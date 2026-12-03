# Hybrid Worker崩溃根因

## 已确认的第一根因

单分片、完整stderr诊断复现了：

```text
ValueError: need at least one array to concatenate
NativeAllEntityKNN.__init__
```

`pipeline._patch_native_globals()`先把`native_common.OUT`改到当前`natural_e2e`输出目录，随后才导入`native_graph`。`native_graph`通过`from native_common import *`复制了被改写的`OUT`，因而错误扫描不存在的`natural_e2e/common_knn`，得到空分片列表。

正确的不可变资产位于`runs/20261128_121800_dccer_graph_mechanism_and_recovery/native_control/common_knn/`：191个分片、190,347行，与`clean_entities.json`严格一致。修复后Graph worker在每次启动时显式绑定该来源，并检查191个分片。

这不是OOM：故障时cgroup没有MemoryMax限制，MemAvailable约412 GiB，四worker合计RSS约58 GiB，无内核OOM证据；也不是SQLite或任务锁故障，四个worker均已取得host slot。

## 已确认的第二根因

修复KNN路径后，单题进入`make_view`并暴露：

```text
KeyError: hybrid-a68dbd3826b41a324680c4e3a9b7d0c5
```

Hybrid使用冻结实验`document_id`，而既有chunk向量文件以精确正文内容Hash作为键。Embedding状态只验证文件Hash和任务数，没有验证`document_id`可直接索引chunk cache。修复采用严格正文相等的内存别名：只有唯一缓存项的文本与冻结passage完全相等时，才把该向量映射到冻结`document_id`；不重新编码、不改写Embedding文件。

## 为什么Dense也没有结果

旧`native_worker`在进入Dense C0之前初始化Graph KNN，因此Graph初始化异常同时阻塞Dense。旧controller还用`any(p.wait()!=0)`短路：任一分片退出就抛错，systemd杀死同cgroup内其余健康分片并整体重启，累计形成29次无产出的循环。

## 实际修复验证

- 固定QID：`00b0671c08ce11ebbd94ac1f6bf848b6`；
- Dense自然检索：成功；
- Graph原生全实体更新：成功处理190,349个视图实体；
- Graph自然检索：成功；
- 机制文件：成功；
- Graph单题正式耗时约47.3秒，协议仍为`FULL_NATIVE_ALL_ENTITY_INCREMENTAL`。

原始失败及修复日志保留在`e2e_recovery/logs/`，历史失败文件未删除。
