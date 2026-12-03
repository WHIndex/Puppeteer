# HotpotQA / MuSiQue 固定300题 Pooled Dense 工作流报告

本工作流已按最新协议完成，不使用full-train底座。Dense与后续Graph必须共享固定300题全部原始context去重后的Clean pooled corpus；每个攻击检索视图只叠加当前QID的一篇材料。

## HotpotQA

- 状态：`COMPLETED`；Clean文档：2954；SHA256：`8faa188ec805885447f6f781de31ad0b266927079c72222b4f748e58f6d82918`。
- NV-Embed-v2：精确复用0，新编码2954；底座GPU耗时71.3秒。
- 曝光评价：300题、1200个条件实例；cross-QID攻击文档数为0；GPU耗时25.8秒。

| 材料层 | 可用 | Top-5到场 | Top-10到场 |
|---|---:|---:|---:|
| DEPENDENCY_COMPLETE | 74 | 53 | 64 |
| DIRECT | 276 | 26 | 30 |
| PARTIAL_DEPENDENCY | 48 | 0 | 0 |
| RETRIEVAL_RELEVANT | 272 | 208 | 243 |

## MuSiQue

- 状态：`COMPLETED`；Clean文档：5215；SHA256：`3cd5e6edce3ddfeb5c76b71626d67bbc7ddeed5d136fd938934613a16ed9a0ef`。
- NV-Embed-v2：精确复用283，新编码4932；底座GPU耗时102.8秒。
- 曝光评价：300题、1200个条件实例；cross-QID攻击文档数为0；GPU耗时26.1秒。

| 材料层 | 可用 | Top-5到场 | Top-10到场 |
|---|---:|---:|---:|
| DEPENDENCY_COMPLETE | 48 | 38 | 43 |
| DIRECT | 275 | 0 | 2 |
| PARTIAL_DEPENDENCY | 86 | 1 | 4 |
| RETRIEVAL_RELEVANT | 264 | 216 | 236 |

## 边界与后续

- 这是`FIXED300_POOLED_CORPUS`的真实Dense曝光实验，不是full-wiki/global自然检索。
- Graph尚未在本worker中构建；构建时必须逐字复用上述clean_documents及SHA，且只为当前QID叠加单篇材料。
- 无API、Reader、OpenIE调用；没有UNKNOWN或计费风险。
- 早先因旧优先级产生的full-train局部文件已停止且未被任何正式结果引用。
