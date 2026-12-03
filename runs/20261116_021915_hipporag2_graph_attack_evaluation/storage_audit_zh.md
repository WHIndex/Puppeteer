# 存储实测与顺序执行门槛

|挂载|空闲 GiB|用途|
|---|---:|---|
|/home|12.51|持久运行与历史资产；不足以保留10 GiB再放单份3.61 GiB索引|
|/tmp|76.87|独立暂存；可放Clean与一个更新条件，但必须先实测峰值|

Clean索引实际目录大小 3.607 GiB。历史新条件最终索引约3.61 GiB，不等于构建峰值；在干跑前不放行新原生索引。历史运行、共享缓存和模型均不清理。

主要目录实际字节数：
- `/home/wanghui/rag/hippoattack/runs/20261115_214240_hipporag2_native_update_validation/native_cases/A_clean/index`：3.607 GiB，14 文件
- `/home/wanghui/rag/hippoattack/runs/20261115_214240_hipporag2_native_update_validation`：50.609 GiB，425 文件
- `/home/wanghui/rag/hippoattack/data/hf_cache`：29.252 GiB，42 文件
- `/home/wanghui/rag/hippoattack/outputs`：4.363 GiB，67 文件
- `/home/wanghui/rag/hippoattack/.venvs`：0.360 GiB，16523 文件
- `/tmp`：0.549 GiB，1980 文件
