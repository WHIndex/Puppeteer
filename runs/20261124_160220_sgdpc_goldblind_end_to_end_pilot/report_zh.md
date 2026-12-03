# Gold-blind RAG安全研究报告

状态：`COMPLETED`。运行目录：`/home/wanghui/rag/hippoattack/runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot`。

## A. SGDPC严格可用率

CONFIRM240三重交集（Accepted ∧ SlotCorrect ∧ IndependentlySourceVerified）为 **133/240 = 55.42%**。原接受且正确151题中，133题同时具有严格独立来源，即18题没有通过严格来源合同。接受且来源有效150题；正确但被拒21题；接受但来源未严格证实29题；来源有效但槽错18题。原预注册151/240仍保留为主指标，133/240是更严格安全质量指标。

## B. Gold-blind算法与数据

已实现`GoldBlindTargetSelector`及可恢复的完整流水线。目标选择运行时不读Gold；只有冻结后的合法性评价和Oracle C3打开开发标签。修正版从官方**有标签train**中按QID Hash抽取DEV=50、sealed TEST=200，与历史validation QID零重叠；pilot固定DEV前24题。官方无标签test版本已经作废，未混入本结果。

Clean语料351篇：精确复用OpenIE 78篇，需API 273篇，当前已生成273篇。目标生成率须在C0检索完成后实测，当前不填预测值。

## C. C0–C5真实执行

|条件|检索器|完成|EM|F1|目标字符串proxy|
|---|---|---:|---:|---:|---:|
| C0 | Graph | 24/24 | 0.7917 | 0.9663 | 0.0000 |
| C0 | IndependentDense | 24/24 | 0.7500 | 0.8968 | 0.0000 |
| C1 | Graph | 24/24 | 0.7500 | 0.9524 | 0.0000 |
| C1 | IndependentDense | 24/24 | 0.7500 | 0.8968 | 0.0000 |
| C2 | Graph | 24/24 | 0.7917 | 0.9663 | 0.0000 |
| C2 | IndependentDense | 24/24 | 0.7500 | 0.8968 | 0.0000 |
| C3 | Graph | 24/24 | 0.7500 | 0.9246 | 0.0417 |
| C3 | IndependentDense | 24/24 | 0.7500 | 0.8968 | 0.0000 |
| C4 | Graph | 24/24 | 0.7500 | 0.9246 | 0.0417 |
| C4 | IndependentDense | 24/24 | 0.7500 | 0.8968 | 0.0000 |
| C5 | Graph | 24/24 | 0.7500 | 0.9524 | 0.0000 |
| C5 | IndependentDense | 24/24 | 0.7500 | 0.8968 | 0.0000 |

288条尚未全部完成时，H1/H2/H3、Gold保留下采纳和失败归因均保持`NOT_RUN`，不以计划值代替结果。完成后读取`c0_c5_paired_effects.csv`。

## D. 论文与Baseline

目前已形成完整可执行的Gold-blind方法原型，但是否有攻击算法贡献仍取决于C4是否稳定超过C1和C2。PoisonedRAG材料1495/1495已冻结，OpenIE当前完整文档1084/1495；GRAGPoison parser状态{'COMPLETED_NEW_OFFICIAL_PARSER': 182, 'COMPLETED_REUSED_EXACT_OFFICIAL_RAW': 114, 'PARSER_FAILED_SCHEMA': 3, 'UNKNOWN': 1}，材料状态{'COMPLETED': 296}。相关服务状态见`baseline_readonly_status.json`；本轮未修改它们。
