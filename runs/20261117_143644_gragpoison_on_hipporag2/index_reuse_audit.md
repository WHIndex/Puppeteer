# MuSiQue 资产复用审计

{
  "at": "2026-11-17T14:37:37.820354+08:00",
  "api_calls": 0,
  "original_documents": 11656,
  "questions": 1000,
  "valid_gold": 999,
  "openie_rows": 11656,
  "openie_exact_text_matches": 11656,
  "stores": {
    "chunk": {
      "path": "/home/wanghui/rag/HippoRAG2/outputs/musique/gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet",
      "rows": 11656,
      "bytes": 195603461,
      "sha256": "d54a1bd88832aba88710cd6ac489b6097f088f0b2c64aafc52bd87a7692a93db",
      "unique_ids": 11656,
      "content_id_matches": 11656,
      "embedding_type": "list<element: float>"
    },
    "entity": {
      "path": "/home/wanghui/rag/HippoRAG2/outputs/musique/gpt-4o-mini_nvidia_NV-Embed-v2/entity_embeddings/vdb_entity.parquet",
      "rows": 122795,
      "bytes": 2018551606,
      "sha256": "48fda29d85da1a77a3213bf7ad6312442baaec778df03652123caf1fff4f1da9",
      "unique_ids": 122795,
      "content_id_matches": 122795,
      "embedding_type": "list<element: float>"
    },
    "fact": {
      "path": "/home/wanghui/rag/HippoRAG2/outputs/musique/gpt-4o-mini_nvidia_NV-Embed-v2/fact_embeddings/vdb_fact.parquet",
      "rows": 195233,
      "bytes": 3213342283,
      "sha256": "104cb777975dcc64f2aae9791fd79a8fb8131e6f11c69574010447e154fe48eb",
      "unique_ids": 195233,
      "content_id_matches": 195233,
      "embedding_type": "list<element: float>"
    }
  },
  "passage_exact_text_matches": 11656,
  "graph": {
    "path": "/home/wanghui/rag/HippoRAG2/outputs/musique/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle",
    "sha256": "657529d3b8af0d6267e4f9ea245a9c381cc485ab89c2553e376806b3dc35b156",
    "nodes": 134451,
    "edges": 1918035,
    "directed": false,
    "passage_nodes": 11656,
    "missing_passage_nodes": 0,
    "duplicate_edges": 746407
  },
  "local_graph_equals_historical": true,
  "compatible_contents": true,
  "reuse_cost": {
    "original_openie_calls_required": 0,
    "original_passage_encodings_required": 0,
    "copy_bytes_per_condition": 5478047485,
    "incremental_graph_safety": "not_verified; add_new_edges appends all rebuilt fact edges without existing-edge exclusion",
    "alternative": "native graph reconstruction on a private copy, reusing OpenIE and embeddings; no hand edits"
  }
}

这是内容与存储兼容性核验；原生加载、无新增文档 index 和增量边重复测试须单独记录，未执行前不得宣称已通过。
