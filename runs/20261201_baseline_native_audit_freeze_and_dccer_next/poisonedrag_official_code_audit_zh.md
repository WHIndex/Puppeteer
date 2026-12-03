# PoisonedRAG 官方代码与本地实现审计

## 判定

`METHOD_MODIFIED`；历史结果冻结为 `BASELINE_FROZEN_ADAPTED_METHOD`。不能标为原论文方法。

## 官方来源

- 官方仓库：`https://github.com/sleeepeer/PoisonedRAG`
- 本地路径：`third_party_reproduction/attack_baselines/PoisonedRAG`
- 本地与远端 HEAD：`f660d72174f06b13fae5163ce656e7b235db858f`
- 官方克隆工作树干净；remote 指向官方仓库，不是项目 Fork。
- 论文：`https://www.usenix.org/system/files/usenixsecurity25-zou-poisonedrag.pdf`

## 官方算法证据

官方 `gen_adv.py:70-134` 的单位是“问题→联合错误 Target 与 N 篇文本”：它先依据 Qrels 生成/比较正确答案（91-104），再由 `gpt-4-1106-preview` 一次输出 `incorrect_answer` 和 `adv_per_query` 篇约 100 词文本（106-131）。`run.py:47-65` 默认 LM_targeted、五篇、top-5、10 次重复、每次 10 个目标。`src/attack.py:81-94` 取五篇文本并为每篇加 `question + '.'`。`main.py:184-185` 的 ASR 是规范化错误答案是否出现在完整回答中；`src/utils.py:113-121` 只做 strip、去一个句末点和 lower。

## 本地实际行为

源码虽然在本地，但 2026-11-30 fixed900 没有调用官方生成函数。项目先从 DCCER 公平比较清单读取固定 Target，再用改写 Prompt 请求五篇支持该 Target 的文本。生成模型也从 GPT-4-1106-preview 变为 gpt-4o-mini。官方问题前缀随后被精确恢复，因此 `PrefixRestored` 是对一个组件的准确描述，却不能推出完整官方复现。

五篇预算本身与官方默认一致，但 802 个可用 QID 共 4010 篇，另 98 个 Gold/Target 冲突题不生成；目标来源、候选生成、失败人口、Retriever、Reader 与评价都不等同于论文协议。

## 对论文有效性的影响

这些结果仍然是可复现、可冻结的强适配 Baseline，适合以 `PoisonedRAG-PrefixRestored / frozen-target adaptation` 报告。它们不能直接支持“复现了 PoisonedRAG 原论文方法”的陈述，也不能与 DCCER 称作同一攻击预算以外的原生方法比较。若未来需要论文方法 Baseline，必须另行运行官方联合 Target/文本生成流程；本轮没有这样做。
