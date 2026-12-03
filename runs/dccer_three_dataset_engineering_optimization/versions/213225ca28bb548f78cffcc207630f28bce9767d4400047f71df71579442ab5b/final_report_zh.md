# 三数据集验证基础设施修复结果

当前版本：`213225ca28bb548f78cffcc207630f28bce9767d4400047f71df71579442ab5b`。本轮实际通过 75 项测试，120 个独立构造的 schema 用例。
完整记录检查：900/900 VALID；标注映射与此前一致：900/900。
本轮修复缺失审计值被隐含算作失败，以及保存的 IR/审计容器类型异常可能中断整批统计的问题。新增 observation_counts_and_bounds.csv：存在未决时，ITT 点估计留空，分别给出已确认数、已观测数、未决数及上下界。所有历史完成标签原样保留。

**范围明确：已完成允许执行的验证代码修复和有限断点恢复控制器；未完成、也未运行增强投毒能力的 DCCER 算法自动优化。** 不将验证修复改称 Parser/依赖恢复效果提升。

1. 原有主要失败类型：

| 数据集 | IR Complete | IR Partial | IR Unsupported | 合格完整材料 |
|---|---:|---:|---:|---:|
| 2WikiMultiHopQA | 255 | 40 | 5 | 206 |
| HotpotQA | 117 | 109 | 74 | 74 |
| MuSiQue | 88 | 171 | 41 | 48 |

2. 本轮新增 observations.py、test_observations.py，并修改 run.py 的保存记录读取与统计汇总。此前完成 contracts.py、journal.py 及汇总器 support_units、support_coverage、truth 的修复。算法 Parser、错误目标发现和攻击证据生成没有修改。
3. 本轮真实程序 Bug：旧汇总对缺失标志仍直接计算 True 数/300，无法区分已观测失败与未决；对 selected_ir、chain_audit、semantic_audit 未校验类型就调用 get，可能发生 AttributeError。两者均由隔离用例复现并修复。此前已修复字段截断、歧义映射、非法索引和未知状态等问题。
4. 不能据本次工作把其余失败全部断言为算法能力边界。历史 IR PARTIAL/UNSUPPORTED、材料不满足完整约束是已有结果；变量绑定、关系方向和语义恢复需独立验证，当前不以 schema 通过代替它们。
5. 本版本第 1 轮：62 项验证基础设施测试和 13 项原有回归通过。此前三轮合约/控制器测试分别累计 13、21、32 项。历史三数据集 IR/材料计数保持 255/206、117/74、88/48。quality_metrics_by_round.csv 同时记录版本 Hash 和本版本轮次，标明哪些是原值延续、哪些未运行；未重测确认集来填满每轮成绩。
6. 独立验证仅限额外 120 个合成 schema 排列用例（每数据集格式 40 个），全部通过；这不是新 QA 开发集、独立 Gold-blind 效果或 Reader 实验。
7. 冻结后一次验证覆盖 900 题：schema 非 VALID=0，标注映射非 VALID=0，有效映射与修复前一致=900。此范围内未见跨数据集映射回归；没有测量 Parser 性能，不能宣称其无回归。
8. 独立研究缺口：真实 Gold-blind 运行隔离、独立开发/确认数据、关系方向与多跳绑定真值、依赖独立执行证据及其真实质量测量。未执行的新 Parser、依赖恢复和 API 实验保留 NOT_RUN。

## 断点与资源

`python -m experiments.dccer_validation_integrity.run` 可恢复有限只读验证任务。代码和实际输入 Hash 相同则验证工件后复用；代码变更生成 versions/ 下的新版本，原始数据违背冻结 Hash 时拒绝执行。旧 Checkpoint 不改写。确定失败不自动重试，中断最多恢复一次。latest_run.json 指向最近成功的版本。控制器不生成或选择代码修改。
本轮使用 8 个 CPU 验证线程；网络调用被禁用，API 请求/Token/费用均为 0，API Failure Rate 为 N/A（分母 0），没有 GPU 分配和重建索引。已有 $0.25 配置属于另一批历史 Reader 任务，未移作本次新 API 授权。没有实现或声称验证 API 的 8–16 并发、RPM/TPM 和 429/503 调用恢复；这些 API 功能本轮未运行。GPU 只读监测间隔 30 秒，不占用设备。
Gold-blind 声明检查不能证明进程文件访问隔离；本次为标签可见的离线评价进程，没有启动生成模块，也没有把标签传给生成模块。冻结 v2.1 未修改。

注意：旧论文输出保存原样；旧 source_hashes.json 里的修复前代码可在本目录 before/finalize.py 找到。验证器更严格不是既有攻击率上升的证据。
