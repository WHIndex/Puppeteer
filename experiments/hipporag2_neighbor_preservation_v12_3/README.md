# V12.3 邻居保留与图/Reset离线因果对照

运行目录：`runs/20261118_172558_hipporag2_neighbor_preservation_v12_3/`。

在已有两种正常更新条件、同一开发组件的两道问题上执行32个离线PPR实例。新增图仅在内存构造，不复制向量或创建新的原生索引，不使用API、GPU、Reader、Recognition。CPU线程最多16。原始语料、历史实验、核心及V9/V10保持只读。

`neighbor_floor`只接收旧图、新图和旧节点集合；对所有旧实体—实体对采用max(old,new)权重，保留全部新增连接。不读取问题、Gold或实验材料标签。图更稳定不等于答案更正确，也可能保留错误旧知识并破坏101邻居预算。

四套图：Clean扩展新孤立节点、只加新连接/补回旧邻居、只应用旧边损失、原生更新。分别施加真实保存的Clean/Updated reset，明确是离线诊断，不是重新执行原生检索。源条件来自V12.1；零新增一致性由V12.2已验证。

`shared.py`冻结协议和来源审核批次；`experiment.py`计算PPR与转移统计；`attribution.py`从已保存排名计算带符号的三因素交互分解；`reviews.py`是本次47段完整原文的明确助理审核，不是人类批准；`qualify.py`区分来源事实、全链和材料资格。

```bash
# 离线测试
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_neighbor_preservation_v12_3/test_experiment.py

# 仅创建新运行；不会自动执行推断
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_neighbor_preservation_v12_3/shared.py

# 对新运行执行；不要覆盖已经完成的历史目录
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_neighbor_preservation_v12_3/experiment.py <新目录>
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_neighbor_preservation_v12_3/qualify.py <新目录>
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_neighbor_preservation_v12_3/attribution.py <新目录>
```

源码固定读取V12.2资格状态，重复prepare会得到同一审核批次；不得将这些按序号写明的审核用于其他来源批次。Gold只用于离线审核与指标。多来源同名、未核验别名和外部事实正确性仍可能限制独立性。
