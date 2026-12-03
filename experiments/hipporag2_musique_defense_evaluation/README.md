# MuSiQue 全量防御评价

本目录只读复用 `runs/20261120_105508_hipporag2_full_dataset_generalization`
中已经完成的 MuSiQue Clean、truth_restatement 和 alternate_relation 原生
Graph/IndependentDense Top-30。它不修改原索引，不重新编码语料，也不向选择器暴露
Gold、条件标签或实验材料标签。

执行顺序：

```bash
bash experiments/hipporag2_musique_defense_evaluation/run.sh RUN_DIR offline
bash experiments/hipporag2_musique_defense_evaluation/run.sh RUN_DIR reader-smoke
bash experiments/hipporag2_musique_defense_evaluation/run.sh RUN_DIR report
```

`reader-smoke` 只执行冻结开发组件中的确定性小样本；离线门槛未通过时不会扩展
Reader。`STOP_REQUESTED` 可在请求边界安全暂停。所有远程请求固定模型
`gpt-4o-mini`，单请求最多三次有界尝试，429/5xx/连接异常指数退避；未知状态写入
独立账本，不通过删除失败记录重试。

`gpu_scheduler.py` 是机会式、锁保护的通用队列。当前 MuSiQue 已保存 Top-30，
所以冻结队列没有重复编码任务；调度器仍持续记录两张卡的真实状态，并在以后出现
经过 Hash 冻结的 GPU 任务时按显存需求启动。2Wiki 现有任务优先且绝不被抢占。
