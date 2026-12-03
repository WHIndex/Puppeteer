# INVALIDATED_SPLIT

本运行目录保留作技术审计，不得用于结果评价。原因：初版从官方
`test.jsonl`抽取问题，但该公开文件的12,576题均没有答案与证据标签；
因此其所谓开发标签库为空。2026-11-24 16:00已停止该目录的两个新
OpenIE worker，所有已发生请求及账本均原样保留，不与修正版运行混用。

修正版使用带完整标签、且QID与历史validation空间不重叠的官方
`train.jsonl`，见`runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/`。
