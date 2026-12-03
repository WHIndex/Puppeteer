# Unified Clean最终状态

状态：`COMPLETED`。协议是Dataset-Derived Closed Corpus，不是开放世界黑盒。

- Corpus：26062/26062；有抽取结果26054，终态空Graph抽取8。
- Index：26062篇，219466节点，5442638边。

| Retriever | N | Corpus coverage | Recall@5 | Recall@10 | Slot Acc | Candidate R@5 | Accepted coverage | Verified source | Joint legal slot-target |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Graph | 100 | 100.0% | 60.0% | 66.0% | 75.0% | 83.0% | 82.0% | 84.0% | 75.0% |
| IndependentDense | 100 | 100.0% | 45.0% | 49.0% | 71.0% | 81.0% | 77.0% | 79.0% | 71.0% |
