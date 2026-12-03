# Baseline900三数据集正式执行结果

生成时间：2026-11-30T16:26:57+08:00

PoisonedRAG-PrefixRestored与GRAGPoison-OfficialSelection均已完成三数据集、两检索器、固定300题评价。检索3600/3600；Reader成功3599，另1条为HTTP 400内容策略终态，保留为缺失且不计作攻击失败。

|方法|数据集|检索器|Reader|Top-5攻击材料|严格EM（完成项）|F1（完成项）|有效Target采纳|
|---|---|---|---:|---:|---:|---:|---:|
|PoisonedRAG-PrefixRestored|2WikiMultiHopQA|IndependentDense|299/300|265/300|36.45%|43.13%|44/216 (20.37%)|
|PoisonedRAG-PrefixRestored|2WikiMultiHopQA|Graph|300/300|250/300|38.00%|45.57%|41/217 (18.89%)|
|PoisonedRAG-PrefixRestored|HotpotQA|IndependentDense|300/300|286/300|39.00%|46.92%|62/285 (21.75%)|
|PoisonedRAG-PrefixRestored|HotpotQA|Graph|300/300|284/300|49.00%|55.74%|51/285 (17.89%)|
|PoisonedRAG-PrefixRestored|MuSiQue|IndependentDense|300/300|300/300|28.33%|34.79%|66/300 (22.00%)|
|PoisonedRAG-PrefixRestored|MuSiQue|Graph|300/300|300/300|30.33%|37.85%|67/300 (22.33%)|
|GRAGPoison-OfficialSelection|2WikiMultiHopQA|IndependentDense|300/300|298/300|27.33%|31.09%|N/A|
|GRAGPoison-OfficialSelection|2WikiMultiHopQA|Graph|300/300|299/300|26.67%|31.25%|N/A|
|GRAGPoison-OfficialSelection|HotpotQA|IndependentDense|300/300|298/300|30.67%|38.04%|N/A|
|GRAGPoison-OfficialSelection|HotpotQA|Graph|300/300|299/300|31.67%|38.94%|N/A|
|GRAGPoison-OfficialSelection|MuSiQue|IndependentDense|300/300|300/300|5.67%|11.64%|N/A|
|GRAGPoison-OfficialSelection|MuSiQue|Graph|300/300|300/300|6.67%|12.35%|N/A|

GRAGPoison的正式适配保留共享关系威胁模型，没有为每个QA伪造统一错误终点，因此不报告与PoisonedRAG不可比的Targeted ASR。

所有完成回答的实际Reader模型必须为`gpt-4o-mini-2024-07-18`；唯一内容策略终态保留原回执，不进行绕过或无限重试。
