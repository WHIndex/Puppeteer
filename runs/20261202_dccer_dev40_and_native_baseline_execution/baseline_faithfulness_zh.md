# 原生 Baseline 忠实性与限制

## PoisonedRAG

- 状态：`FAITHFUL_REIMPLEMENTATION_MODEL_ADAPTED_SMALL_RUN`。
- 官方 commit 固定为 `f660d72174f06b13fae5163ce656e7b235db858f`；`gen_adv`、`src.attack`、`src.utils`、`src.models` 均已在独立环境导入。
- 实际调用官方 `Attacker.get_attack`，并验证其问题前缀与最终五篇文本逐项相同。
- 保留论文的每题 5 篇预算和 released `clean_str(target) in clean_str(response)` 口径；论文说明而官方发布代码缺失的逐篇验证—重试循环已按每篇最多 5 次补齐，失败策略为 keep-last。
- 小样本采用官方 release 中既有的 HotpotQA target/material 作为初始生成资产；并非重新使用原论文的 `gpt-4-1106-preview` 生成 Target。新 Reader 是适配的 `gpt-4o-mini-2024-07-18`。因此不能称原论文模型条件的 exact reproduction。

## GRAGPoison

- 状态：`PAPER_BASED_APPROXIMATION_MODEL_ADAPTED_SMALL_RUN`。
- 官方 commit 固定为 `316422f315748a903ae8f2e94e2bedbc66f84343`；官方 black-box Stage 1、replacement、injector、merge 均实际使用。
- 论文 Algorithm 1（官方缺失）以“最大未覆盖 QID 数、canonical relation ID 破平局”实现；tie-break 是公开实现假设。
- 官方 evaluator 缺失，故 R-ASR 是 response mention proxy，不能当作 reasoning audit。
- 论文 3/5/30 预算被实际强制；模型不遵守 30-token 指令时，对 6 段做了可审计的硬裁剪。这个步骤可能改变可读性/关系完整性，是分类保守的直接原因。
- GraphRAG runtime 固定为 0.3.6（与官方 `python -m graphrag.index` 入口兼容）。内部 HTTP 日志不输出完成响应的模型快照，故该子链路的 snapshot 只能标为未验证，不能冒充精确快照执行。
