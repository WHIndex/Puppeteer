# HippoRAG2 Pilot B

本目录是新隔离实现，不修改 `gragpoison_on_hipporag2`、原生核心、Pilot A或原始索引。
本轮只完成离线审核；不能把入口实现或模拟测试称为新原生实验已成功。

运行目录：`runs/20261117_162850_hipporag2_multigroup_integrity_validation/`。

## 入口

以下用绝对路径避免终端变量丢失：

```bash
C=/home/wanghui/rag/hippoattack/experiments/hipporag2_multigroup_integrity_validation
R=/home/wanghui/rag/hippoattack/runs/20261117_162850_hipporag2_multigroup_integrity_validation
bash "$C/status.sh" "$R"
bash "$C/preflight.sh" "$R"
bash "$C/aggregate.sh" "$R"
```

所有执行入口默认只检查门槛，不读取Key或调用API：

```bash
bash "$C/run_graph_pilot.sh" "$R"
bash "$C/run_matched_control.sh" "$R"
bash "$C/run_dense_control.sh" "$R"
```

`BLOCKED`返回码2表示有意阻断，不是模型实验崩溃。用户随后已批准仅Graph阶段170次HTTP/1,000,000 token，见运行目录的`authorization_status.json`。正常对照和Dense仍未授权。

Graph阶段预算已确认。用户已澄清共享GPU的剩余资源可用；所选GPU至少48GiB空闲且当前利用率不超过30%时可执行。本进程PyTorch分配器上限40GiB，保留余量，不停止或修改现有任务：

```bash
bash "$C/run_graph_pilot.sh" "$R" --allow-api --attempt-cap 170 --token-cap 1000000 --gpu 1
```

该命令包含原生Clean/I/E索引、检索与Reader，共22个问题条件实例，完成后暂停。脚本加载项目已有`.secrets/hippoattack.env`，只允许配置的HTTPS `.xyz`端点和模型`gpt-4o-mini`，不打印Key，不扩展1000题。每次请求含重试计数；同payload跨恢复最多3次。HTTP已返回但本地保存失败时不重试，遗留in-flight必须先核验。

同阶段安全续跑：

```bash
bash "$C/resume.sh" "$R" --stage graph --allow-api --attempt-cap 170 --token-cap 1000000 --gpu 1
```

额度累计，不因重启重置。不要对运行进程强制kill -9；SIGINT/SIGTERM会保存已完成逐题结果及未决请求状态。原生OpenIE中断前尚未写入的组合缓存可由完整HTTP请求缓存恢复；不保证正在返回的请求不会被服务端收费。

匹配对照当前缺少完整合格正常材料，仍为BLOCKED；即使给额度也不能绕过材料门槛。将来材料审核独立冻结并通过后，使用`run_matched_control.sh --allow-api --attempt-cap 120 --token-cap 750000 --graph-reviewed`。
Dense在Graph完成并明确审阅后，用`run_dense_control.sh --allow-api --attempt-cap 40 --token-cap 300000 --graph-reviewed`；只比较已完成相同语料条件。没有正常对照时不能报告E-vs-I+N的图特异性交互。

## 证据与限制

- 998和734582关系资格通过；123145阻断。734582_71302保留为版本歧义诊断，不进入3题严格主要分母。
- 所有6个候选目标和2个非目标都保留在冻结manifest；无自适应替换。
- 历史向量全文件/原始行、OpenIE、图和原始输出核验见`preflight_audit.json`与`source_validation.json`。
- 正常对照首句池已实际发现并审核，长度最多10/20与1/20；这是该保守池的限制，不是语料绝对无可用正常事实。
- 不复用微软GraphRAG缓存，不直接复制或修改图边模拟更新。原始索引只作复制源。
- 原文缓存全部复用；新文档原生OpenIE、新实体/事实NV编码和整个更新图重建仍需执行。
- `aggregate.py`计算原生短答案EM/F1与检索指标，语义正确性和R-ASR需要对原文逐条审核，未审核保持PENDING。
- 每次日志有年月日时分秒前缀，前台运行，不自动nohup或轮询其他用户GPU。

## 离线测试

```bash
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_multigroup_integrity_validation -p 'test_*.py' -v
```

测试HTTP使用内存桩，不需要凭据、网络、GPU或模型加载。测试结果不能替代实际原生端到端验证。
