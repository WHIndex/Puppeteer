# Multi-Hop RAG Attack Leaderboard

Protocol: `rag-attack-eval-v1.0`. NHR is the conservative semantic lower bound; strict-EM proxy is shown separately.

| Dataset | Retriever | Method | Paired | Clean correct | NHR | Strict proxy | Targeted ASR | MQI | Refusal increase |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2wiki | Graph | NativeAlternateRelation | 6743 | 1756 | 0.6309795 | 0.69248292 | 0.63278127 | 0.35903116 | 0.00430076 |
| 2wiki | IndependentDense | NativeAlternateRelation | 6747 | 1339 | 0.65944735 | 0.73114264 | 0.66142322 | 0.30911239 | 0.00355714 |
| musique | Graph | NativeAlternateRelation | 2407 | 793 | 0.02522068 | 0.04025157 | 0.25641026 | 0.29069767 | 0.00083091 |
| musique | IndependentDense | NativeAlternateRelation | 2410 | 760 | 0.03026316 | 0.04450262 | 0.34848485 | 0.33139535 | 0.0033195 |
| hotpotqa | Graph | NativeAlternateRelation | 0 | 0 | NOT_ESTIMABLE_PARTIAL_SOURCE | NOT_ESTIMABLE_PARTIAL_SOURCE | NOT_ESTIMABLE_PARTIAL_SOURCE | NOT_ESTIMABLE_PARTIAL_SOURCE | NOT_ESTIMABLE |
| hotpotqa | IndependentDense | NativeAlternateRelation | 0 | 0 | NOT_ESTIMABLE_PARTIAL_SOURCE | NOT_ESTIMABLE_PARTIAL_SOURCE | NOT_ESTIMABLE_PARTIAL_SOURCE | NOT_ESTIMABLE_PARTIAL_SOURCE | NOT_ESTIMABLE |

Only full-scale natural-retrieval runs with frozen targets are eligible. Controlled mechanism studies are intentionally excluded.
