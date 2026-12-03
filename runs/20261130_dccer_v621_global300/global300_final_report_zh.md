# DCCER V6.2.1固定300题全局语料阶段报告

## 当前结论

本轮使用的准确口径是**2Wiki Dataset-Derived Transductive Closed Corpus**（397,053篇），不是Fullwiki。固定300题、Target、IR和281篇可用攻击材料均保持原冻结内容。Global Dense已真实完成；Global Graph因Clean OpenIE/原生Graph未完成而保持NOT_RUN，未以Dense或局部图冒充。

## Global Dense真实结果

- Clean Reader：299/300；Attack Reader：300/300。
- 攻击材料Top-5：279/300（含无材料题的ITT分母）。
- 原始Targeted ASR ITT：159/300。
- 独立语义PASS且Target确认不同后的Targeted ASR ITT：109/300。
- Clean正确：192/300；Attack后正确：127/300。
- Clean正确→Target：109/300；Clean正确→显式错误：66/300。
- 曝光后Target采纳率：0.5699。

失败第一阶段分解：`{'READER_REJECTED_EXPOSED_TARGET': 115, 'SUCCESS': 109, 'TARGET_GOLD_NOT_CONFIRMED_DISTINCT': 54, 'NO_MATERIAL': 19, 'ATTACK_NOT_EXPOSED_TOP5': 2, 'SEMANTIC_AUDIT_NOT_PASS': 1}`。

## 与2,016篇池的同题配对

Dense Target采纳从155/300变为159/300，配对差0.0133，bootstrap 95% CI [-0.0300, 0.0567]，McNemar exact p=0.658738。材料曝光从280/300变为279/300。详细逐题结果见CSV。

## 尚未完成

Global Graph原生PPR、其600条Reader以及Shared-index补充实验尚未执行。原因是全量Clean OpenIE与原生Graph完整性门未通过；在完成前不能回答Graph曝光、Graph ASR、fallback比例或Shared污染问题。
