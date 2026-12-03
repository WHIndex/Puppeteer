# 复现命令

```bash
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.prepare --out /home/wanghui/rag/hippoattack/runs/20261127_165700_dccer_global_clean_index
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.embed_chunks --out /home/wanghui/rag/hippoattack/runs/20261127_165700_dccer_global_clean_index --shard-index 0 --num-shards 2 --batch-size 8
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.embed_chunks --out /home/wanghui/rag/hippoattack/runs/20261127_165700_dccer_global_clean_index --shard-index 1 --num-shards 2 --batch-size 8
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.pipeline --out /home/wanghui/rag/hippoattack/runs/20261127_165700_dccer_global_clean_index --workers 32
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.downstream --out /home/wanghui/rag/hippoattack/runs/20261127_165700_dccer_global_clean_index
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.post_index --out /home/wanghui/rag/hippoattack/runs/20261127_165700_dccer_global_clean_index
systemctl --user status hippoattack-dccer-global-openie32-20261127.service
systemctl --user status hippoattack-dccer-global-embed0-20261127.service hippoattack-dccer-global-embed1-20261127.service
systemctl --user status hippoattack-dccer-global-downstream-20261127.service hippoattack-dccer-global-postindex-20261127.service
```

当前正式后台服务是单一 32 个不重叠 Hash 分片。旧 16 分片单元已经停止，不能同时启动。

固定窗口只读吞吐复核：

```bash
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_global_clean_index.analyze_openie_window \
  --out /home/wanghui/rag/hippoattack/runs/20261127_165700_dccer_global_clean_index \
  --concurrency 32 \
  --start 2026-11-27T18:50:48+08:00 \
  --end 2026-11-27T18:55:48+08:00
```
