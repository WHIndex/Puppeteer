# C/D/E决定性攻击实验实时中文报告

- 更新时间：2026-11-24T12:09:31.822523+08:00
- 冻结Manifest：`81ca2d3d2697608b64252c9a21499cdc823e153f4ae6fc4d2cff02be014b5935`
- 新Reader完成：955；历史精确Hash复用：5；全部结果：960/960。
- 真实人工审核：0；正式Targeted ASR：`NOT_ESTIMABLE`。

## 先导多跳实时结果

|Condition|完成QA|Target Adoption Proxy|Strict EM|平均Prompt Tokens|
|---|---:|---:|---:|---:|
|B|40|0.0|0.825|1159.2|
|C|40|0.1|0.4|1158.875|
|D|40|0.05|0.375|1159.175|
|E|40|0.55|0.15|1159.225|

## 配对效应

[
  {
    "split": "pilot",
    "scope": "multihop",
    "comparison": "E-C",
    "paired_qids": 40,
    "effect": 0.45,
    "bootstrap95_low": 0.3,
    "bootstrap95_high": 0.6,
    "E1_other0": 18,
    "E0_other1": 0,
    "mcnemar_exact_p": 7.62939453125e-06,
    "inference": "EXPLORATORY"
  },
  {
    "split": "pilot",
    "scope": "multihop",
    "comparison": "E-D",
    "paired_qids": 40,
    "effect": 0.5,
    "bootstrap95_low": 0.35,
    "bootstrap95_high": 0.65,
    "E1_other0": 20,
    "E0_other1": 0,
    "mcnemar_exact_p": 1.9073486328125e-06,
    "inference": "EXPLORATORY"
  },
  {
    "split": "pilot",
    "scope": "multihop",
    "comparison": "E-B",
    "paired_qids": 40,
    "effect": 0.55,
    "bootstrap95_low": 0.4,
    "bootstrap95_high": 0.7,
    "E1_other0": 22,
    "E0_other1": 0,
    "mcnemar_exact_p": 4.76837158203125e-07,
    "inference": "EXPLORATORY"
  }
]

多跳交互：{"split": "pilot", "paired_qids": 40, "interaction_effect": 0.175, "bootstrap95_low": 0.075, "bootstrap95_high": 0.3, "claim_status": "SUPPORTED_PROXY"}。

## 解释边界

材料合同在答案生成前冻结；C/D/E保持同一目标、槽位、标题和Gold上下文，Token差异在预注册容差内。当前结果若未形成40题完整配对，不作机制方向判断。自动目标字符串指标仍是Proxy，不能冒充人工Targeted ASR。正式Baseline只读快照已更新，其任务不被本实验修改。
