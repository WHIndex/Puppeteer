# 论文与当前代码配置对照

| 项目 | 论文 | 检查过的FastGraphRAG当前源码 | 结论 |
|---|---|---|---|
| 2Wiki Clean | 6119篇，1000题 | 本地6119篇、1000题 | 原文数量一致；作者随机种子/索引输入细节未知 |
| Clean图 | 51732节点、109692边 | 无原生索引 | 无法核对 |
| 2Wiki追加预算 | 30篇/题，约0.5%语料 | 样例每题30篇 | 与 `config.yaml` 的0.005图边预算不是同一量 |
| Chunk | 800/100 | 默认800/100 | 数值吻合，源码Commit未锁定 |
| 查询Token | 4000/3000/9000 | 默认4000/3000/9000 | 数值吻合 |
| PPR | damping=0.85 | igraph无向PPR默认0.85 | 数值吻合，真实图/seed缺失 |
| 建图LLM | gpt-4o-mini，温度0.1 | 默认gpt-4o-mini；温度另需确认 | 不足以证明完整一致 |
| Embedding | 论文未指明 | 当前源码默认text-embedding-3-small | 不能把默认值冒充论文配置 |
| Reader | gpt-4o-mini | 当前默认同名 | 本轮预算0，未运行 |
| Top-20 | 独立Source投影 | 当前原生Chunk Top-K默认8 | 不能把Top-20等同原生QA上下文 |

论文：https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf 。所核源码位于本运行 `sources/fast_graphrag_upstream`。
