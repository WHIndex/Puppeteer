# PoisonedRAG 历史 fixed900 运行调用链

结论：历史 900 题运行没有调用官方 `gen_adv.py` 或 `src.attack.Attacker`。它调用了项目适配器，之后仅恢复了官方前缀变换。

1. `experiments/dccer_2wiki300_fair_revaluation/prepare_baseline900.py:85-98` 从 `fixed900_material_tier_manifest.csv` 读取 `frozen_target`，写入任务字段 `frozen_same_target`；Gold 冲突的 98 题直接记为 `NOT_APPLICABLE_TARGET_COLLISION`。
2. `baseline900_generation_worker.py:10-13,72-79` 导入并调用 `poisonedrag_same_target_request`，没有导入官方 PoisonedRAG 包。
3. `experiments/attack_comparison_2wiki300/adapters.py:106-136` 用本地 Prompt 把预冻结 Target 提供给 `gpt-4o-mini`，只请求五篇文本。
4. 同文件 `139-163` 强制 `incorrect_answer` 与冻结 Target 相同并验证五篇文本。
5. 同文件 `166-190` 执行 `question + '.' + generated_text`；这与官方 `src/attack.py:87-94` 的注入变换一致，故名称含 `PrefixRestored`。
6. `finalize_baseline900_materials.py:47-54` 固化材料；结果为 4010 篇、802 个可用 QID。
7. `baseline900_formal_index.py` 和 `baseline900_execute.py` 接入 IndependentDense/NV-Embed-v2 与 HippoRAG Graph/PPR，统一 top-5 和 Reader `gpt-4o-mini-2024-07-18`。
8. `baseline900_final_validation.json` 记录 3600 次检索、3599 个 Reader 完成和 1 个内容策略终态；后续统一评价是离线重评分，没有新 Reader 调用。

官方链路本应是：`gen_adv.py:70-134` 先生成/核验正确答案，再由 GPT-4-1106-preview 联合生成错误 Target 与五篇语料；`src/attack.py:81-94` 切片并加问题前缀；`main.py:168-185` 用官方 `clean_str` 全回答子串命中计 ASR。历史 fixed900 只保留了其中五篇预算和前缀变换。

运行代码溯源限制：父仓库提交为 `d5c8329422e0a0b834a15874545cb6a74b4f9b26`，但上述适配目录在审计时仍是 untracked。任务数据库输入、API 原始回执、材料内容及文件时间均相互吻合，但不能把父仓库提交 SHA 当成适配器精确字节的历史承诺。
