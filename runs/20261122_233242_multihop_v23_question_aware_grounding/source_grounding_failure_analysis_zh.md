# Source Grounding失败分析

旧75条RELATION_EXTRACTION_MISS中，V2.3标记为：{'QUERY_RELATION_MISMATCH': 74, 'TRUE_RELATION_EXTRACTION_MISS_CANDIDATE': 1}。`TRUE_RELATION_EXTRACTION_MISS_CANDIDATE`仍不是人工确认的OpenIE漏召回。

旧141条边中50条`RELATION_SUPPORTED`是边级局部状态；6条Source完整是链级全边通过；63条不完整链中的17条`NONE`表示该边通过但同链其他边失败。三者分母与层级不同，不矛盾。后续20条差异来自绑定、约束、冲突或同链其他边失败。
