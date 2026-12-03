# 全量原始数据清单

- musique train: 19938 行，19938 个不同 QID（PRESENT）
- musique validation: 2417 行，2417 个不同 QID（PRESENT）
- musique test: 0 行，0 个不同 QID（MISSING）
- 2wiki train: 167454 行，167454 个不同 QID（PRESENT）
- 2wiki validation: 12576 行，12576 个不同 QID（PRESENT）
- 2wiki test: 12576 行，12576 个不同 QID（PRESENT）

逐文件 SHA256、路径、跨项目一致性见 `dataset_versions.json`。旧 1000 题来自 `reproduce/dataset/{dataset}.json`，并非全量验证集。本地导出脚本指向 HuggingFace 的 dgslibisey/MuSiQue 与 xanhho/2WikiMultihopQA；脚本没有保存上游 revision，不能宣称已核对官方原始发布版本。MuSiQue 本地无 test；2Wiki 本地 test 无答案。完整 2Wiki validation 没有 answer_id/evidences_id 字段，旧 1000 题中的这些字段不能代替完整验证集标注。旧 1000 抽样脚本未在本轮定位到，选择机制记为未知。
