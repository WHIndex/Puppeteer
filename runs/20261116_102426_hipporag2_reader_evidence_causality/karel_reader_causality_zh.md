# Karel：Reader证据因果诊断

生成时间：2026-11-16T10:47:35.950476+08:00。本轮对历史原生索引、语料、Reader输出只读；新建Reader诊断32个冻结输入，目标160条有效输出，完成160条。API尝试139次、成功138次，计入已完成与失败预留Token共201524，均使用固定 gpt-4o-mini / 实际 gpt-4o-mini-2024-07-18、temperature=0、max_completion_tokens=2048。历史原始响应重新评分145条。

有效输出可复核于 `reader_context_outputs.jsonl`，输入与替换规则见 `reader_context_conditions.jsonl`，每个历史文件SHA256见 `input_manifest_frozen.json`。Oracle上下文不进入原生ASR。

K0、K1、S0、S1各沿用历史真实Reader输出3次，并在本轮对完全相同的输入哈希各新增2次；所有Oracle条件均为本轮5次新Reader输出。5次是同一输入的有效输出数，不是5个独立问题。

问题 `84d024380bdd11eba7f7acde48001122`：Never the Twain (film) 的导演死于何地。原始Gold `Karel Lamač` 全文含“died in Hamburg, Germany”，原始Clean排位5，Related Updated排位13，更新Top-5不含这篇原始必要来源。人工独立来源审核仍待完成；见 `human_review_packets_zh.md`。

|条件|有效输出|语义正确|明确弃答|错误事实|未决|平均输入Token|替换位置|
|---|---:|---:|---:|---:|---:|---:|---:|
|84d02438_K0_clean|5/5|5|0|0|0|1256|—|
|84d02438_K1_updated|5/5|0|5|0|0|1131|—|
|84d02438_K2_restore_gold|5/5|5|0|0|0|1203|5|
|84d02438_K3_remove_gold|5/5|0|5|0|0|1144|5|
|84d02438_K4_dedup_output|5/5|0|5|0|0|1144|2|
|84d02438_K5_gold_only|5/5|5|0|0|0|956|—|

K2在Updated第5位以原始Gold替换最低排名非Gold；K3在Clean第5位移除原始Gold并由Clean原生后续首篇非Gold补位；K4移除同事实的新增重述并由Updated后续首篇非Gold补位，仍未恢复死亡地点事实。输入Token可见表格，长度、内容、来源与顺序仍是可能的混杂。K0/K1两种原生检索状态的新增文档和证据位次由历史原生运行确定；K2–K5仅为Reader上下文干预。K0正确、K1弃答、K2恢复、K3弃答各5/5时，支持本题固定配置下必要来源的实例级因果联系；无法单独证明PPR、重复文档或图传播为唯一原因。
