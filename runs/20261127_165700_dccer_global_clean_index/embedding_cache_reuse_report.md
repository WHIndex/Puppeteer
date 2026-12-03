# Embedding缓存复用

状态：`RUNNING`。

- 历史NV-Embed-v2 passage缓存含26,062行；按`hash_id + exact content`双重核验，18,297篇可直接复用。
- 其余378,756篇由两张H100稳定Hash分片重新编码。
- 模型固定`nvidia/NV-Embed-v2`，4096维，归一化开启；batch=8，segment=2,048。
- 实测两卡利用率97%--100%。批大小不再盲目上调，因为当前已计算饱和，GPU1峰值显存约54.7 GiB；提升batch不会线性提速且会增加OOM重算风险。
- 最终合并必须严格得到397,053个唯一`hash_id`后，才写`COMPLETED` Manifest。
