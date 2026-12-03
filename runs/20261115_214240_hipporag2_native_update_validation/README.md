# 原生良性知识更新配对验证

本目录是独立实验执行器。历史 HippoRAG2 核心、旧索引和旧运行只读；新的索引和查询 Trace 写入 `runs/<timestamp>_hipporag2_native_update_validation/`。

主运行目录：`runs/20261115_214240_hipporag2_native_update_validation/`。所有问题、Gold 来源、材料及 SHA-256 在首次原生更新前冻结。只有 `native_start_gate.json` 的状态为 `READY_FOR_NATIVE_BENIGN_UPDATE` 时才允许运行。执行器会检查统一 API 账本、磁盘和八小时截止时间，并在中断时保留部分结果，不自动重提失败条件。

本次主要命令（已启动的运行不要并发重复启动）：

```bash
bash experiments/hipporag2_native_update_validation/launch.sh
```

该脚本从项目自己的 `.secrets/hippoattack.env` 读取凭据，不在日志中写入密钥。外部请求限于冻结的 `gpt-4o-mini`，最大 200 次尝试、600000 tokens、并发 2；本地 NV-Embed-v2 不下载新权重。默认不调用 Reader。

完成后的离线重算：

```bash
R=runs/20261115_214240_hipporag2_native_update_validation
P=/home/anaconda/envs/hippoattack/bin/python
$P -B experiments/hipporag2_native_update_validation/collect.py --run "$R"
$P -B experiments/hipporag2_native_update_validation/audit_openie.py --run "$R"
$P -B experiments/hipporag2_native_update_validation/evidence_review.py --run "$R"
$P -B experiments/hipporag2_native_update_validation/mechanism.py --run "$R"
$P -B experiments/hipporag2_native_update_validation/adjudicate.py --run "$R"
$P -B experiments/hipporag2_native_update_validation/report.py --run "$R"
$P -B experiments/hipporag2_native_update_validation/validate.py --run "$R"
```

`A_clean` 使用历史验证的 Paired Rebuilt Clean 副本，B/C 各从相同旧 Clean OpenIE 与 Embedding 快照重新构图。B 是原始支持事实的来源保持重述，C 是无关真实事实的来源保持重述，均非独立出版来源。Graph Top-5/Top-6 在每个条件共用查询向量和 Recognition 接受集，使用原生 PPR 两次计算；Dense 来自同一更新索引。报告同时给出原始 Gold 文档覆盖、严格来源核验及机器辅助等价事实覆盖。未被审查的等价或其他 Top-5 文档不能计作已证明的真实证据缺失。
