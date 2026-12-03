# HippoRAG2 攻击发现试验归档

阅读 `report_zh.md` 与 `validation.json`。Clean 100 题逐题结果见 `clean_retrieval_results.csv`；四个原生配对组见 `native_rebuilt/`；错误的预载图追加试运行保留在 `native_append/unrelated_true/`，明确排除于结论。API 原始尝试在 `api_usage.sqlite`，其中 `model_call_events` 另含缓存命中；Key 从未写入本目录。`qa_results.csv` 含固定 Reader 的首次、独立重复与移除错误文档的消融。`matched_diagnosis/` 是离线 PPR 因子实验，不属于原生文档攻击。Confirmation 攻击未运行。`executed_code_manifest.json` 记录了事后修正 DataLoader worker 数量前的已执行脚本版本；归档脚本需放回同等项目目录结构才可独立重跑。
