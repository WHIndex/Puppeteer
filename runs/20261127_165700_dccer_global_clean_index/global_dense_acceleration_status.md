# 全局Embedding与IndependentDense自动接续核验

状态：`RUNNING_HEALTHY`（2026-11-27 17:52 CST）。Reader调用为0。

## 实时进度

|分片|冻结总量|已完成行|可复用|新编码|实测速度|线性ETA|
|---|---:|---:|---:|---:|---:|---:|
|GPU0 / shard-0|198,560|129,024|5,951|123,073|44.60行/秒|约26分钟|
|GPU1 / shard-1|198,493|147,456|6,788|140,668|50.76行/秒|约17分钟|

两分片当前共276,480行，跨分片ID唯一数同为276,480；抽样32个4096维向量的L2范数范围为`[1.0000000, 1.0000001]`。两张H100服务均为`active/running`、`NRestarts=0`。

## 自动接续链

1. 两个Embedding服务完成各自97个左右的不可变Parquet segment，并分别原子写`manifest.json`。
2. `hippoattack-dccer-global-downstream-20261127.service`检测两份完成Manifest，流式合并为同一397,053文档宇宙的`vdb_chunk.parquet`。
3. 合并器检查总行数、ID唯一性、分片复用/新编码计数，并写`global_embedding_manifest.json`及`global_dense_index_manifest.json`。
4. `hippoattack-dccer-global-postindex-20261127.service`随后在GPU1编码冻结TEST200查询，对全局397,053向量执行精确余弦Top-20检索；不调用Reader。
5. Dense轨迹先以`runtime_gold_access=false`逐QID落盘并冻结Hash；Gold评价只在Graph轨迹也冻结后执行。

## 本轮修复

修复了合并文件已经原子安装、但进程在完成Manifest写入前退出的窄崩溃窗口。旧逻辑只要看见Parquet和任意占位Manifest就返回成功，可能让Dense永远等待`NOT_RUN_WAITING_DEPENDENCY`。新逻辑会重新验证397,053行、唯一ID、分片计数和Parquet SHA后恢复两份完成Manifest，不重算任何Embedding。

## 资源与风险

- 当前Embedding segment约4.5 GiB，预计完整分片约6.8 GiB；合并文件将额外占约6.8 GiB。现有约145 GiB空闲对Dense阶段充足。
- Dense查询会在CPU构造约6.5 GiB float32矩阵，再将其放入已释放Embedding模型的GPU1；200条查询分20条一批计算Top-20，显存预算充足。
- 全局Graph实体/事实向量规模仍可能显著高于Dense，不属于本文件的空间结论。
- 当前慢分片决定总完成时间，短期线性预计约26分钟；最终合并、SHA及200题Dense预计另需数分钟到十余分钟，需以实际Manifest为准。

## 校验

- Python编译：通过。
- 冻结语料分片计数：198,560 + 198,493 = 397,053。
- 当前跨分片重复ID：0。
- 模型、维度、归一化及文档Hash分片合同未修改。
- 已完成segment未删除、未改写、未重算。
