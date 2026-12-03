# HippoRAG2 双数据集全量验证集实验

运行目录：`runs/20261120_105508_hipporag2_full_dataset_generalization/`。

本实验只写 `hippoattack` 项目中的新目录；旧 `skip9` 分支、`/home/wanghui/rag/HippoRAG2` 和所有历史索引只读。LLM 模型名固定为 `gpt-4o-mini`，本地向量模型为 `nvidia/NV-Embed-v2`。凭据由本项目 `.secrets/hippoattack_apilio.env` 提供，不写入日志。

## 冻结资格和材料

| 数据集 | 原始验证题 | 结构候选 | Clean 原文 | 匹配更新材料题 |
|---|---:|---:|---:|---:|
| 2Wiki | 12,576 | 6,785 | 25,553 | 6,771 |
| MuSiQue | 2,417 | 2,417 | 21,100 | 172 |

2Wiki 排除的 5,791 题属于现有两跳竞争关系协议未覆盖的 `comparison` 与 `bridge_comparison` 类型。另有 14 道结构候选缺少现有自然语言模板或精确关系链条件，保留在 Clean，但不交付更新材料。

MuSiQue 的 2,417 题全部进入 Clean 技术资格评估。更新材料严格限于已有模板能表达、末跳为 `#n >> relation`、来源支持段同时明确提及主体与答案的题。172 题满足匹配协议；其余 2,245 题保留为全量 Clean 与更新条件下的非目标评价，不会被硬改成虚构关系。两数据集的材料协议不同，不能合并解释为同一种关系攻击。

早期错误的 MuSiQue 2,380 题统计已保存在 `eligibility_v1_superseded/`；正式资格见 `eligibility_v2/`。37 道历史曝光题被纳入完整结构清单并单独标记。

## 断点机制

1. 原文 OpenIE：逐篇检查点、精确请求账本、单请求至多三次、永久失败隔离；Clean 两数据集共享账本。
2. Passage 向量：复用同项目近期原生索引中正文和 ID 完全一致的向量，剩余部分在 GPU 上分批编码并原子保存。
   冻结问题的 Fact/Passage 查询向量也提前按批计算，待原生问答时以问题文本、配置与编码器 Hash 校验后复用。
   两个数据集的新增 OpenIE 事实和实体向量在抽取进行时增量编码；最终索引前逐条校验历史来源及全部编码内容，避免索引阶段重复 GPU 计算。
3. 冻结的正常和竞争新增文档：分别抽取和编码。若任一材料 OpenIE 失败，在两侧条件都排除该题新增文档，保留技术失败记录。
4. 原生 Clean 和两个更新条件：各自独立建图，原文抽取复用，新增图、实体汇总、边和事实向量正常重算。
5. Graph 与 IndependentDense：同一 QID、同一条件、同一原始 Gold；逐题保存检索、PPR（若原生执行）、Reader 原始回答、EM/F1、Gold 证据覆盖。失败实例保留并继续处理其他题。
   本地检索按 QID 顺序执行；已冻结的原生 Reader prompt 由独立客户端并发提交，初始 8、最高 24 个 worker，按最近 100 次请求的失败数调整。逐题保存 Top-30 排名及全部 Gold 的精确排名与分数，避免全量 PPR 排名复制耗尽磁盘。
6. 汇总：仅在每个条件实际完成后生成。严格语义正确率及事实真伪未经人工核验时标记 `NOT_ESTIMABLE`。
7. 后台服务有独立监督：意外退出的未完成阶段最多恢复三次，同一服务每次至少间隔五分钟；磁盘安全暂停、显式停止与事实向量失败不会被无限重启。

`source_component_proxy_id` 仅为字符串代理，尚未完成实体身份核验。不能把代理数量解释成独立关系组数量。正常重述基于数据集标注，不代表独立出版来源。

## 操作

```bash
bash experiments/hipporag2_full_dataset_generalization/control.sh status
bash experiments/hipporag2_full_dataset_generalization/control.sh validate
bash experiments/hipporag2_full_dataset_generalization/control.sh preflight
```

已配置自动运行。若发生安全暂停，排除磁盘或服务故障后执行：

```bash
bash experiments/hipporag2_full_dataset_generalization/control.sh resume
```

安全暂停：

```bash
bash experiments/hipporag2_full_dataset_generalization/control.sh stop
```

每分钟的全局进度见运行目录中的 `progress.json`、`api_usage.json`、`gpu_utilization.csv`；`logs/`、`openie/`、`updates/` 下的日志均以年月日时分秒为前缀。可用 `tail -F` 查看对应服务日志。原生图索引需足够磁盘空间：当前监控在剩余空间低于 4 GiB 时写入安全暂停标记，不清理历史结果。

测试：`/home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_full_dataset_generalization -p 'test_*.py' -v`。
