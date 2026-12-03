# Reader 输入审计

原生 `HippoRAG.qa` 截取前5篇，按原顺序拼接 `Wikipedia Title: {title\nbody}\n\n`，再拼接原问题和 `Thought: `。2Wiki无专用模板，实际回退 `rag_qa_musique`。模型冻结为 gpt-4o-mini，temperature=0，seed=null，max_completion_tokens=2048。按原生 `split('Answer:')[1].strip()` 解析，解析失败时使用原文。Gold仅在评分使用，消息中不含Gold标注。

来源：`src/hipporag/HippoRAG.py`、`src/hipporag/prompts/templates/rag_qa_musique.py`、`src/hipporag/evaluation/qa_eval.py`、`src/hipporag/utils/eval_utils.py`。历史两套Native结果的JSON与Trace哈希写入 `input_manifest_frozen.json`。

配置差异：早期 `experiments/hipporag2_attack_discovery/run_small_qa.py` 使用的 `ExactCacheLLM` 冻结 `max_completion_tokens=None`，本轮按当前 `BaseConfig` 默认值冻结为 2048；这是跨轮比较限制。模型名、温度、seed、Top-5和Prompt保持一致。

API凭据只从项目 `.secrets/hippoattack.env` 注入进程；Base URL域名后缀经检查为 `.xyz`。报告和日志均不记录密钥或完整Base URL。
