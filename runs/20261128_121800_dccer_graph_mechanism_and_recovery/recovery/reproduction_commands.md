# 离线复现

在项目根目录、已安装的hippoattack Python环境下：

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.recovery_tests
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.recovery_run --tag iteration2 --phase evaluate
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.recovery_confirmation all --workers 8
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.recovery_source_audit
```

已有预测会按Hash检查并复用；确认抽样不会重新选择。旧第一轮源码保存在iteration1/source_snapshot，第二轮保存在iteration2/source_snapshot，最终冻结源码在final_source_snapshot。所有命令无API/GPU调用。小规模端到端只读取pilot30已冻结输入，由Graph执行器单独管理，不调用上述离线命令重建正式GPU任务。
