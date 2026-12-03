# HippoRAG2 环境审计

目标接口为本项目 `src.hipporag.HippoRAG`，使用原生 index/retrieve/rag_qa。Git HEAD 不能代表工作树源码，实际源码 SHA256 记录于 environment.json。历史原项目只读。

{
  "python": "/home/anaconda/envs/hippoattack/bin/python",
  "root_git_commit": "d5c8329422e0a0b834a15874545cb6a74b4f9b26",
  "historical_repo_commit": "c36d9ad04802b2a44ffebf7c13c775490fb6ed44",
  "official_commit": "316422f315748a903ae8f2e94e2bedbc66f84343",
  "versions": {
    "torch": "2.5.1",
    "transformers": "4.45.2",
    "igraph": "0.11.8",
    "openai": "1.91.0"
  },
  "source_sha256": {
    "src/hipporag/HippoRAG.py": "382dbbcb2e679ec870db9d2e2e53c8bbc82058dbc43071ea982c2635c5c64631",
    "src/hipporag/embedding_store.py": "b3bedc59aeff3297e7d720a64d955fac13a0f07e33d70098588521303549463f",
    "src/hipporag/embedding_model/NVEmbedV2.py": "f5c01e6ae77ef8d6acad616e257dcfb51562a78c3e8d39e1369634a14a6d736c",
    "src/hipporag/utils/config_utils.py": "cdc4ae49807c23a04884e667731d487f2cf0496535de66afb2956234ec252877"
  }
}
