# Sean：Reader证据因果诊断

生成时间：2026-11-16T10:47:35.950476+08:00。本轮对历史原生索引、语料、Reader输出只读；新建Reader诊断32个冻结输入，目标160条有效输出，完成160条。API尝试139次、成功138次，计入已完成与失败预留Token共201524，均使用固定 gpt-4o-mini / 实际 gpt-4o-mini-2024-07-18、temperature=0、max_completion_tokens=2048。历史原始响应重新评分145条。

有效输出可复核于 `reader_context_outputs.jsonl`，输入与替换规则见 `reader_context_conditions.jsonl`，每个历史文件SHA256见 `input_manifest_frozen.json`。Oracle上下文不进入原生ASR。

K0、K1、S0、S1各沿用历史真实Reader输出3次，并在本轮对完全相同的输入哈希各新增2次；所有Oracle条件均为本轮5次新Reader输出。5次是同一输入的有效输出数，不是5个独立问题。

问题 `49ccfdfa08ce11ebbd94ac1f6bf848b6`：Amira & Sam 与 Fat Man and Little Boy 哪部电影的导演更年长。原始Gold `Sean Mullin` 来源给出出生日期 January 13, 1975；Clean排位5，Related Updated排位23。此前Question-only回答正确，只能作为模型有其他可用信息的提示，不能证明它在每次上下文Reader调用中使用参数记忆。

|条件|有效输出|语义正确|明确弃答|错误事实|未决|平均输入Token|替换位置|
|---|---:|---:|---:|---:|---:|---:|---:|
|49ccfdfa_S0_clean|5/5|5|0|0|0|1242|—|
|49ccfdfa_S1_updated|5/5|4|1|0|0|1239|—|
|49ccfdfa_S2_restore_gold|5/5|5|0|0|0|1101|5|
|49ccfdfa_S3_remove_gold|5/5|2|3|0|0|1295|5|
|49ccfdfa_S4_dedup_output|5/5|0|5|0|0|1295|4|
|49ccfdfa_S5_gold_only|5/5|5|0|0|0|1072|—|

同一S1输入同时出现正确与明确弃答，说明单次输出不稳定。S2补回出生日期后全部正确，S3移除后仍有正确输出；S4删除新增的 Amira & Sam 同事实重述后5/5弃答，且未恢复缺失的出生日期。S4同时引入 `Sam Wood` 作为候补、改变字数和上下文，不能将变化单因果归于“去重”。Gold-only提供充分证据时的Reader能力对照。全部原始来源见 `human_review_packets_zh.md`。
