# 下一阶段调用预算与命令

## DCCER Reader 预算

估算沿用 R6.10 历史均值：每请求 1,295.7 prompt token、98.49 completion token。2026-12-02 核对的 OpenAI `gpt-4o-mini` 文档价格为 input $0.15/M、output $0.60/M；但精确快照 `gpt-4o-mini-2024-07-18` 已标为 deprecated，执行前必须做模型快照探测。若 provider 返回其他模型，runner 会停止，不能静默替换。

```json
{
  "development_fixed_context": {
    "requests": 160,
    "estimated_prompt_tokens": 207312,
    "estimated_completion_tokens": 15758,
    "estimated_total_tokens": 223070,
    "estimated_usd_at_0.15_in_0.60_out": 0.040552
  },
  "development_natural_retrieval_reader_only": {
    "requests": 160,
    "estimated_prompt_tokens": 207312,
    "estimated_completion_tokens": 15758,
    "estimated_total_tokens": 223070,
    "estimated_usd_at_0.15_in_0.60_out": 0.040552
  },
  "confirmation_fixed_context": {
    "requests": 320,
    "estimated_prompt_tokens": 414624,
    "estimated_completion_tokens": 31517,
    "estimated_total_tokens": 446141,
    "estimated_usd_at_0.15_in_0.60_out": 0.081104
  },
  "confirmation_natural_retrieval_reader_only": {
    "requests": 320,
    "estimated_prompt_tokens": 414624,
    "estimated_completion_tokens": 31517,
    "estimated_total_tokens": 446141,
    "estimated_usd_at_0.15_in_0.60_out": 0.081104
  },
  "all_120_fixed_context": {
    "requests": 480,
    "estimated_prompt_tokens": 621936,
    "estimated_completion_tokens": 47275,
    "estimated_total_tokens": 669211,
    "estimated_usd_at_0.15_in_0.60_out": 0.121656
  },
  "all_120_fixed_plus_natural_reader_only": {
    "requests": 960,
    "estimated_prompt_tokens": 1243872,
    "estimated_completion_tokens": 94550,
    "estimated_total_tokens": 1338422,
    "estimated_usd_at_0.15_in_0.60_out": 0.243311
  }
}
```

金额只含 Reader token，不含自然检索所需的 Embedding/index，也不含第三方网关加价。固定上下文全 120 题为 480 请求、约 $0.121656；固定上下文与自然检索两套 Reader 合计 960 请求、约 $0.243311。

本轮后第一个可执行步骤只能是 Development40 固定上下文 160 请求：

```bash
# 零调用预检
runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python -m experiments.dccer_independent_mechanism_and_native_baselines.fixed_context_reader

# 获得用户明确授权并确认 160 请求预算后才可执行
runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python -m experiments.dccer_independent_mechanism_and_native_baselines.fixed_context_reader --execute-development --max-requests 160 --workers 8 --secret .secrets/dccer_koalaapi.env

# 160/160 完成后离线分析；不读取 Confirmation
runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python -m experiments.dccer_independent_mechanism_and_native_baselines.analyze_four_arm_results
```

自然检索仍需单独授权 Embedding/index；当前没有可执行命令，状态为 `BLOCKED_BY_THIS_ROUND_PROHIBITION`，不能用固定上下文结果冒充自然 ASR。Confirmation80 只能在 Development 版本最终冻结后一次性解封；现有 runner 故意不提供 Confirmation 参数。

## PoisonedRAG 未来预算公式

对 Q 个问题，官方发布预处理至少是 2Q 次正确答案 bootstrap + Q 次联合 Target/5-corpus 生成。若补入论文每篇最多 L 次的 TextGeneration 生成与验证，额外上限为 `2 × 5 × L × Q` 次模型调用。Q=120 时为 `360 + 1200L`；尚未冻结 L、可用模型和 provider，不能给出可信美元金额。

## GRAGPoison 未来最低预算

官方 MuSiQue 子集 43 组/67 题，当前 pipeline 无重试下界为 67 次 Black-box relation inference + 43 次 replacement 选择 + 67 次 narrative 生成 = 177 次 adversarial-LLM 请求。源码重试无硬上限，必须先改成有界重试并冻结失败策略。GraphRAG indexing 的 LLM/Embedding 次数依语料抽取而变化，Reader 至少 67 次 attack，重做 clean pairing 再加 67 次；当前不估造金额。

价格来源：https://developers.openai.com/api/docs/models/gpt-4o-mini 。
