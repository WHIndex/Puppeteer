# 复现与后续执行入口

## 纯离线、零 API 校验

```bash
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_priority_local_index.prepare \
  --out runs/20261127_175154_dccer_priority_local_index
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_priority_local_index.offline_chain \
  --out runs/20261127_175154_dccer_priority_local_index
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_priority_local_index.seed_traces \
  --out runs/20261127_175154_dccer_priority_local_index
```

上述三步不会调用 API、GPU 或 Reader。

## 已执行的缺失检索分片

IndependentDense 不调用 API；Graph 只调用冻结的 `gpt-4o-mini` query recognition，不调用 OpenIE，也不调用 Reader。已有 24 道 trace 会幂等跳过，仅补齐 26 道。本轮四个分片均已完成，以下命令再次运行只会复用检查点。

```bash
CUDA_VISIBLE_DEVICES=0 /home/anaconda/envs/hippoattack/bin/python -B \
  -m experiments.dccer_priority_local_index.retrieve \
  --out runs/20261127_175154_dccer_priority_local_index \
  --gpu 0 --retriever IndependentDense --shard-index 0 --num-shards 2

CUDA_VISIBLE_DEVICES=1 /home/anaconda/envs/hippoattack/bin/python -B \
  -m experiments.dccer_priority_local_index.retrieve \
  --out runs/20261127_175154_dccer_priority_local_index \
  --gpu 0 --retriever IndependentDense --shard-index 1 --num-shards 2
```

Graph 使用同样的 2 分片参数并将 retriever 改为 `Graph`。两个 retriever 已达到 50/50，并已按先预测冻结、后 Gold 评价的顺序完成：

```bash
/home/anaconda/envs/hippoattack/bin/python -B \
  -m experiments.dccer_priority_local_index.evaluate \
  --out runs/20261127_175154_dccer_priority_local_index --phase predict
/home/anaconda/envs/hippoattack/bin/python -B \
  -m experiments.dccer_priority_local_index.evaluate \
  --out runs/20261127_175154_dccer_priority_local_index --phase evaluate
/home/anaconda/envs/hippoattack/bin/python -B \
  -m experiments.dccer_priority_local_index.finalize \
  --out runs/20261127_175154_dccer_priority_local_index
```
