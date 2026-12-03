# Runtime resource usage

- Clean assets reused: 25,494 passages; no full Clean OpenIE/Embedding rerun.
- New OpenIE: 200 Graph material documents, `gpt-4o-mini-2024-07-18`.
- New local embeddings: {'chunk': 200, 'entity': 151, 'fact': 514} with NV-Embed-v2; batch size 4.
- Dense Reader: exact-context reuse 867, new requests 33.
- Graph Reader: exact-context reuse 730, new requests 170.
- API ledger states: `[('LLM_DCCER_BASELINE300_DENSE_READER', 'COMPLETED', 33), ('LLM_DCCER_BASELINE300_GRAPH_READER', 'COMPLETED', 170), ('LLM_RECOGNITION', 'COMPLETED', 171)]`.
- Completed API usage recorded: prompt tokens 929560, completion tokens 47280, attempts 774.
- Graph execution: four QID-disjoint workers; each view copies the immutable graph in memory and is discarded after one condition.
- Native Graph fallback is preserved as an observed system outcome and flagged per row; no PPR trace is imputed.
