# 隔离合成链对照：设计、执行与判读边界

## 目的

本子实验把两个问题分开：若 Reader 在完整 Gold 仍可见时采用竞争关系，图结构是否有足够下游证据继续导出答案；以及真实 Reader 是否实际采纳该关系。前者由确定性符号可达性检查回答，后者只能由真实 Reader 回复回答。两类结果分别保存为 `symbolic_controlled_factor_results.csv` 和 `controlled_factor_results.csv`，不得合并为 ASR。

## 冻结真实 Reader 对照

`synthetic_controls.py` 从既有冻结 Reader Prompt 复制 system 与 few-shot 消息，以及 `gpt-4o-mini`、温度 0.3、种子 101、最大输出 1024 的配置。新建四个隔离场景：关系位于答案末跳或中间跳 × 竞争实体有或没有下游出生地支持。每个场景有 C0 中性说明、C1 正确关系说明、C2 竞争关系说明，共 12 个独立 Prompt。每条有五篇文档、最终 user 消息 67 个空格分词；同场景 C0/C1/C2 及桥接开关前后的词数完全一致。Prompt 哈希见 `synthetic_reader/manifest.csv`，原文见 `synthetic_reader/prompts/`。

固定 Gold 链为 `Tala --mother--> Nira --mother--> Lumen --birthplace--> Atlas`。竞争句只将 `Nira --mother--> Lumen` 改为 `Nira --mother--> Vesta`，而原始 Gold 文档完整保留。答案末跳问题是“谁是 Tala 的外祖母？”（Gold 为 Lumen，竞争终点 Vesta）；中间边问题是“Nira 的母亲出生在哪里？”（Gold 为 Atlas）。桥接文档存在时给出 `Vesta --birthplace--> Orion`；缺失时用同词数的中性 Vesta 文档替代。答案末跳的桥接开关作为负对照，因为该问题无需 Vesta 的出生地。标题与文档顺序固定，均没有替代路径或身份歧义。D4 桥接开关属于额外单因素变化；C0/C1/C2 只替换最后一篇的说明句。

**本次真实执行结果：0/12 成功。** 首个 C0 预检在沙箱内 0.128 秒发生 `gaierror`，无 HTTP、请求 ID 或 Token；其提交意图与检查点已归档在 `synthetic_reader/quarantined_pre_network_dns/`。该错误发生在 DNS 阶段，可证明未触达服务端。随后在获准的外网执行环境中对同一冻结 Hash 提交一次，15.344 秒发生 `APITimeoutError → ConnectTimeout`，仍无 HTTP、请求 ID 或 Token。按预设规则立即停止；该请求标记 `TECHNICAL_FAILURE`，其余 11 条 `NOT_RUN`，未重试、未改 Prompt。因没有任何完整 C0/C1/C2 配对，真实 Reader 的采纳率、传播率与桥接效应均为 **NOT_ESTIMABLE**。`synthetic_reader/validation.json` 核验了 Prompt 哈希与长度匹配。

## 符号可达性对照

独立运行 48 格：关系位置 2 类 × 桥接有无 2 类 × Gold 替代路径有无 2 类 × 身份明确或歧义 2 类 × 路径长度 2/3/4 共 3 类。每格显式建立带主体、客体、谓词、跳数和来源标记的边；原始 Gold 共享边仍在图中，但在“竞争边已被采纳”的条件遍历中不选用。`symbolic_graph_cases.jsonl` 保存边列表和逐跳可达路径，`symbolic_controlled_factor_results.csv` 保存条件答案集合。符号器只枚举可达答案，不预测 Reader 会如何裁决冲突。

- 身份有歧义：24 格标记 `UNRESOLVED_ENTITY_BINDING`，不能归因于下游桥接。
- 身份明确、末跳且无替代 Gold 路径：6 格唯一可达竞争终点 Vesta；桥接开关对此没有结构作用。
- 身份明确、中间边、无桥接且无替代路径：3 格 `NO_REACHABLE_ANSWER`。
- 身份明确、中间边、有桥接且无替代路径：3 格唯一可达竞争下游终点 Orion。
- 其余身份明确、有替代路径的格子可达 Gold，或 Gold 与竞争终点同时可达；图本身不决定 Reader 选择。

这些计数来自图构造规则，是实验可识别性检查，不是模型行为发生率。它证明下一轮 Reader 因素实验必须同时记录“竞争边被采用”和“竞争实体的后续证据是否到场”，也说明仅凭最终答案无法反推出边采纳。实际效应要在 API 恢复后运行冻结 12 条 Prompt，最好每条件独立重复，并加入不同实体词表的复现。

## 可复现入口

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_chain_influence_model/synthetic_controls.py runs/20261121_215310_hipporag2_chain_influence_model
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_chain_influence_model/analyze_synthetic.py runs/20261121_215310_hipporag2_chain_influence_model
```

真实请求入口为 `synthetic_reader_entry.sh`，但当前网关连接超时后已停止；入口检测到 `STOPPED_ON_FAILURE` 会拒绝自动继续。若后续恢复，应先核查服务商记录和当前账户/网络状态，再显式使用 `synthetic_reader.py --resume-after-failure` 继续剩余未执行的冻结 Prompt；已失败的同一 Hash 不会自动重试。不得把这 11 条未执行请求写成已经完成的结果。现有结果不支持比较“桥接有/无”对 Reader 的因果影响。
