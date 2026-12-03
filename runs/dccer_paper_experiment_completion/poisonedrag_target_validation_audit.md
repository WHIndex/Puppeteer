本轮只对冻结回答进行逐字判定回归，10/10 均不满足官方整段包含条件；未调用生成器，未修改验证规则。

这证明失败发生在已有回答与验证合同的交互，不能证明仅由模型版本导致。没有确定的解析错误可修复。

官方配置 gpt-4-0613 / temperature 0.1 / max_tokens 150；冻结适配回执 gpt-4o-mini-2024-07-18 / temperature 0 / max_tokens 128。官方接口返回 raw message.content，没有最终答案抽取。

HotpotQA-30已有成功运行复用了官方发布 Target/材料、Attacker、Contriever，属于模型适配复现；它没有证明新的2Wiki Target生成通过。

原始逐题证据：../four_native_baselines_engineering_completion/poisonedrag/per_qid.jsonl。
成功环境证据：../20261202_dccer_fact_matched_and_goldblind_next/poisonedrag_successful_environment_reuse_audit.md。
