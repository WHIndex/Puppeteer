# HippoRAG2 三例独立证据复核运行

生成脚本：`experiments/hipporag2_independent_evidence_audit/audit.py`。本次只读冻结语料、原生 Trace、图索引和历史 Reader 记录；没有调用 API、OpenIE、Embedding、Reader 或重建索引。

先看 `validation.json` 与 `report_zh.md`；逐篇证据看三份 `*_full_evidence.md` 及 `evidence_support_matrix.csv`；外部网页访问结果看 `external_source_access.json`。

交给真人审核员时，A、B 分别只收到对应 `blind_review_packet_reviewer_*.md` 和自己在 `human_review_form.csv` 中的空白行。`blind_mapping_custodian.json` 仅由实验协调人保存，审核完成后再解盲。当前 `human_review_status.json` 为 `pending_human_review`，没有真人签署。
