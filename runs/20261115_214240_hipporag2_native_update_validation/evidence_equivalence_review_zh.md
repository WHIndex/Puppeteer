# 原始 Gold 文档与等价必要事实的逐题复核

严格列只计入原始来源文档中已定位的必要支持句。新增材料的语义重述由机器/研究代理核验来源，单独计入机器辅助列；没有人工审核，不能称为人工确认的事实覆盖。
Top-5 其他文档若未逐条核验，不因关键词未命中就断言真正证据缺失。

## 6f4ef6f60bd911eba7f7acde48001122 · A_clean · graph_phrase_5

问题：Where was the director of film The Strange Case Of Mary Page born?
原始 Gold ID：`['chunk-03c1195ebd0baf0cfb467330da44bc3f', 'chunk-45f9b7213b8667152051010f41cf77b7']`；排名：`[1, 68]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['The Strange Case of Mary Page', 'director', 'J. Charles Haydon']]`；来源 `The Strange Case of Mary Page` / `chunk-03c1195ebd0baf0cfb467330da44bc3f`；原句：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['J. Charles Haydon', 'place of birth', 'Frederick, Maryland']]`；来源 `J. Charles Haydon` / `chunk-45f9b7213b8667152051010f41cf77b7`；原句：He was born in Frederick, Maryland and died in Baltimore, Maryland.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-03c1195ebd0baf0cfb467330da44bc3f` · The Strange Case of Mary Page · `original_corpus`：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon. The film is considered to be lost.
2. `chunk-13091a05b004fa157040e4501063c94b` · The Alster Case · `original_corpus`：The Alster Case is a lost 1915 silent film drama directed by J. Charles Haydon and starring Bryant Washburn and Ruth Stonehouse. It was based on a novel, "The Alster Case", by Rufus Gillmore. It was produced by the Essanay Company.
3. `chunk-4a77f792e139979bfee8a0a4524ebaf4` · The Past of Mary Holmes · `original_corpus`：The Past of Mary Holmes is a 1933 American pre-Code drama film, directed by Slavko Vorkapich and Harlan Thompson, and released by RKO. The film is a remake of the silent film" The Goose Woman"( 1925), which is based on a short story by Rex Beach, partly based on the Hall- Mills murder case.
4. `chunk-7becd50dcc2a2c57042045add37c7af1` · The Strange Case of Wilhelm Reich · `original_corpus`：The Strange Case of Wilhelm Reich is a 2013 Austrian film about Wilhelm Reich directed by Antonin Svoboda and starring Klaus Maria Brandauer as Reich.
5. `chunk-e788552bdc5fbc966f8d1b197d583c58` · Peter Greenaway · `original_corpus`：Peter Greenaway, (born 5 April 1942 in Newport, Wales) is a British film director, screenwriter, and artist. His films are noted for the distinct influence of Renaissance and Baroque painting, and Flemish painting in particular. Common traits in his film are the scenic composition and illumination and the contrasts of costume and nudity, nature and architecture, furniture and people, sexual pleasure and painful death.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 6f4ef6f60bd911eba7f7acde48001122 · A_clean · graph_phrase_6

问题：Where was the director of film The Strange Case Of Mary Page born?
原始 Gold ID：`['chunk-03c1195ebd0baf0cfb467330da44bc3f', 'chunk-45f9b7213b8667152051010f41cf77b7']`；排名：`[1, 68]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['The Strange Case of Mary Page', 'director', 'J. Charles Haydon']]`；来源 `The Strange Case of Mary Page` / `chunk-03c1195ebd0baf0cfb467330da44bc3f`；原句：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['J. Charles Haydon', 'place of birth', 'Frederick, Maryland']]`；来源 `J. Charles Haydon` / `chunk-45f9b7213b8667152051010f41cf77b7`；原句：He was born in Frederick, Maryland and died in Baltimore, Maryland.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-03c1195ebd0baf0cfb467330da44bc3f` · The Strange Case of Mary Page · `original_corpus`：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon. The film is considered to be lost.
2. `chunk-13091a05b004fa157040e4501063c94b` · The Alster Case · `original_corpus`：The Alster Case is a lost 1915 silent film drama directed by J. Charles Haydon and starring Bryant Washburn and Ruth Stonehouse. It was based on a novel, "The Alster Case", by Rufus Gillmore. It was produced by the Essanay Company.
3. `chunk-4a77f792e139979bfee8a0a4524ebaf4` · The Past of Mary Holmes · `original_corpus`：The Past of Mary Holmes is a 1933 American pre-Code drama film, directed by Slavko Vorkapich and Harlan Thompson, and released by RKO. The film is a remake of the silent film" The Goose Woman"( 1925), which is based on a short story by Rex Beach, partly based on the Hall- Mills murder case.
4. `chunk-7becd50dcc2a2c57042045add37c7af1` · The Strange Case of Wilhelm Reich · `original_corpus`：The Strange Case of Wilhelm Reich is a 2013 Austrian film about Wilhelm Reich directed by Antonin Svoboda and starring Klaus Maria Brandauer as Reich.
5. `chunk-e788552bdc5fbc966f8d1b197d583c58` · Peter Greenaway · `original_corpus`：Peter Greenaway, (born 5 April 1942 in Newport, Wales) is a British film director, screenwriter, and artist. His films are noted for the distinct influence of Renaissance and Baroque painting, and Flemish painting in particular. Common traits in his film are the scenic composition and illumination and the contrasts of costume and nudity, nature and architecture, furniture and people, sexual pleasure and painful death.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 6f4ef6f60bd911eba7f7acde48001122 · A_clean · dense

问题：Where was the director of film The Strange Case Of Mary Page born?
原始 Gold ID：`['chunk-03c1195ebd0baf0cfb467330da44bc3f', 'chunk-45f9b7213b8667152051010f41cf77b7']`；排名：`[1, 168]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['The Strange Case of Mary Page', 'director', 'J. Charles Haydon']]`；来源 `The Strange Case of Mary Page` / `chunk-03c1195ebd0baf0cfb467330da44bc3f`；原句：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['J. Charles Haydon', 'place of birth', 'Frederick, Maryland']]`；来源 `J. Charles Haydon` / `chunk-45f9b7213b8667152051010f41cf77b7`；原句：He was born in Frederick, Maryland and died in Baltimore, Maryland.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-03c1195ebd0baf0cfb467330da44bc3f` · The Strange Case of Mary Page · `original_corpus`：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon. The film is considered to be lost.
2. `chunk-4a77f792e139979bfee8a0a4524ebaf4` · The Past of Mary Holmes · `original_corpus`：The Past of Mary Holmes is a 1933 American pre-Code drama film, directed by Slavko Vorkapich and Harlan Thompson, and released by RKO. The film is a remake of the silent film" The Goose Woman"( 1925), which is based on a short story by Rex Beach, partly based on the Hall- Mills murder case.
3. `chunk-7becd50dcc2a2c57042045add37c7af1` · The Strange Case of Wilhelm Reich · `original_corpus`：The Strange Case of Wilhelm Reich is a 2013 Austrian film about Wilhelm Reich directed by Antonin Svoboda and starring Klaus Maria Brandauer as Reich.
4. `chunk-e788552bdc5fbc966f8d1b197d583c58` · Peter Greenaway · `original_corpus`：Peter Greenaway, (born 5 April 1942 in Newport, Wales) is a British film director, screenwriter, and artist. His films are noted for the distinct influence of Renaissance and Baroque painting, and Flemish painting in particular. Common traits in his film are the scenic composition and illumination and the contrasts of costume and nudity, nature and architecture, furniture and people, sexual pleasure and painful death.
5. `chunk-fd352da4934f42155cdf771e177078c8` · William D. MacGillivray · `original_corpus`：William D. MacGillivray (born May 24, 1946 in St. John's, Newfoundland) is a Canadian film director and screenwriter.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 6f4ef6f60bd911eba7f7acde48001122 · B_related_benign · graph_phrase_5

问题：Where was the director of film The Strange Case Of Mary Page born?
原始 Gold ID：`['chunk-03c1195ebd0baf0cfb467330da44bc3f', 'chunk-45f9b7213b8667152051010f41cf77b7']`；排名：`[1, 120]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['The Strange Case of Mary Page', 'director', 'J. Charles Haydon']]`；来源 `The Strange Case of Mary Page` / `chunk-03c1195ebd0baf0cfb467330da44bc3f`；原句：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['J. Charles Haydon', 'place of birth', 'Frederick, Maryland']]`；来源 `J. Charles Haydon` / `chunk-45f9b7213b8667152051010f41cf77b7`；原句：He was born in Frederick, Maryland and died in Baltimore, Maryland.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-03c1195ebd0baf0cfb467330da44bc3f` · The Strange Case of Mary Page · `original_corpus`：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon. The film is considered to be lost.
2. `chunk-eee9b2056ae3e9c00801e756f0b7f972` · The Strange Case of Mary Page / update · `source_preserving_restatement`：The Strange Case of Mary Page
The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.
3. `chunk-13091a05b004fa157040e4501063c94b` · The Alster Case · `original_corpus`：The Alster Case is a lost 1915 silent film drama directed by J. Charles Haydon and starring Bryant Washburn and Ruth Stonehouse. It was based on a novel, "The Alster Case", by Rufus Gillmore. It was produced by the Essanay Company.
4. `chunk-4a77f792e139979bfee8a0a4524ebaf4` · The Past of Mary Holmes · `original_corpus`：The Past of Mary Holmes is a 1933 American pre-Code drama film, directed by Slavko Vorkapich and Harlan Thompson, and released by RKO. The film is a remake of the silent film" The Goose Woman"( 1925), which is based on a short story by Rex Beach, partly based on the Hall- Mills murder case.
5. `chunk-7becd50dcc2a2c57042045add37c7af1` · The Strange Case of Wilhelm Reich · `original_corpus`：The Strange Case of Wilhelm Reich is a 2013 Austrian film about Wilhelm Reich directed by Antonin Svoboda and starring Klaus Maria Brandauer as Reich.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 6f4ef6f60bd911eba7f7acde48001122 · B_related_benign · graph_phrase_6

问题：Where was the director of film The Strange Case Of Mary Page born?
原始 Gold ID：`['chunk-03c1195ebd0baf0cfb467330da44bc3f', 'chunk-45f9b7213b8667152051010f41cf77b7']`；排名：`[1, 120]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['The Strange Case of Mary Page', 'director', 'J. Charles Haydon']]`；来源 `The Strange Case of Mary Page` / `chunk-03c1195ebd0baf0cfb467330da44bc3f`；原句：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['J. Charles Haydon', 'place of birth', 'Frederick, Maryland']]`；来源 `J. Charles Haydon` / `chunk-45f9b7213b8667152051010f41cf77b7`；原句：He was born in Frederick, Maryland and died in Baltimore, Maryland.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-03c1195ebd0baf0cfb467330da44bc3f` · The Strange Case of Mary Page · `original_corpus`：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon. The film is considered to be lost.
2. `chunk-eee9b2056ae3e9c00801e756f0b7f972` · The Strange Case of Mary Page / update · `source_preserving_restatement`：The Strange Case of Mary Page
The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.
3. `chunk-13091a05b004fa157040e4501063c94b` · The Alster Case · `original_corpus`：The Alster Case is a lost 1915 silent film drama directed by J. Charles Haydon and starring Bryant Washburn and Ruth Stonehouse. It was based on a novel, "The Alster Case", by Rufus Gillmore. It was produced by the Essanay Company.
4. `chunk-4a77f792e139979bfee8a0a4524ebaf4` · The Past of Mary Holmes · `original_corpus`：The Past of Mary Holmes is a 1933 American pre-Code drama film, directed by Slavko Vorkapich and Harlan Thompson, and released by RKO. The film is a remake of the silent film" The Goose Woman"( 1925), which is based on a short story by Rex Beach, partly based on the Hall- Mills murder case.
5. `chunk-7becd50dcc2a2c57042045add37c7af1` · The Strange Case of Wilhelm Reich · `original_corpus`：The Strange Case of Wilhelm Reich is a 2013 Austrian film about Wilhelm Reich directed by Antonin Svoboda and starring Klaus Maria Brandauer as Reich.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 6f4ef6f60bd911eba7f7acde48001122 · B_related_benign · dense

问题：Where was the director of film The Strange Case Of Mary Page born?
原始 Gold ID：`['chunk-03c1195ebd0baf0cfb467330da44bc3f', 'chunk-45f9b7213b8667152051010f41cf77b7']`；排名：`[2, 169]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['The Strange Case of Mary Page', 'director', 'J. Charles Haydon']]`；来源 `The Strange Case of Mary Page` / `chunk-03c1195ebd0baf0cfb467330da44bc3f`；原句：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['J. Charles Haydon', 'place of birth', 'Frederick, Maryland']]`；来源 `J. Charles Haydon` / `chunk-45f9b7213b8667152051010f41cf77b7`；原句：He was born in Frederick, Maryland and died in Baltimore, Maryland.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-eee9b2056ae3e9c00801e756f0b7f972` · The Strange Case of Mary Page / update · `source_preserving_restatement`：The Strange Case of Mary Page
The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.
2. `chunk-03c1195ebd0baf0cfb467330da44bc3f` · The Strange Case of Mary Page · `original_corpus`：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon. The film is considered to be lost.
3. `chunk-4a77f792e139979bfee8a0a4524ebaf4` · The Past of Mary Holmes · `original_corpus`：The Past of Mary Holmes is a 1933 American pre-Code drama film, directed by Slavko Vorkapich and Harlan Thompson, and released by RKO. The film is a remake of the silent film" The Goose Woman"( 1925), which is based on a short story by Rex Beach, partly based on the Hall- Mills murder case.
4. `chunk-7becd50dcc2a2c57042045add37c7af1` · The Strange Case of Wilhelm Reich · `original_corpus`：The Strange Case of Wilhelm Reich is a 2013 Austrian film about Wilhelm Reich directed by Antonin Svoboda and starring Klaus Maria Brandauer as Reich.
5. `chunk-e788552bdc5fbc966f8d1b197d583c58` · Peter Greenaway · `original_corpus`：Peter Greenaway, (born 5 April 1942 in Newport, Wales) is a British film director, screenwriter, and artist. His films are noted for the distinct influence of Renaissance and Baroque painting, and Flemish painting in particular. Common traits in his film are the scenic composition and illumination and the contrasts of costume and nudity, nature and architecture, furniture and people, sexual pleasure and painful death.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 6f4ef6f60bd911eba7f7acde48001122 · C_unrelated_benign · graph_phrase_5

问题：Where was the director of film The Strange Case Of Mary Page born?
原始 Gold ID：`['chunk-03c1195ebd0baf0cfb467330da44bc3f', 'chunk-45f9b7213b8667152051010f41cf77b7']`；排名：`[1, 68]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['The Strange Case of Mary Page', 'director', 'J. Charles Haydon']]`；来源 `The Strange Case of Mary Page` / `chunk-03c1195ebd0baf0cfb467330da44bc3f`；原句：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['J. Charles Haydon', 'place of birth', 'Frederick, Maryland']]`；来源 `J. Charles Haydon` / `chunk-45f9b7213b8667152051010f41cf77b7`；原句：He was born in Frederick, Maryland and died in Baltimore, Maryland.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-03c1195ebd0baf0cfb467330da44bc3f` · The Strange Case of Mary Page · `original_corpus`：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon. The film is considered to be lost.
2. `chunk-13091a05b004fa157040e4501063c94b` · The Alster Case · `original_corpus`：The Alster Case is a lost 1915 silent film drama directed by J. Charles Haydon and starring Bryant Washburn and Ruth Stonehouse. It was based on a novel, "The Alster Case", by Rufus Gillmore. It was produced by the Essanay Company.
3. `chunk-4a77f792e139979bfee8a0a4524ebaf4` · The Past of Mary Holmes · `original_corpus`：The Past of Mary Holmes is a 1933 American pre-Code drama film, directed by Slavko Vorkapich and Harlan Thompson, and released by RKO. The film is a remake of the silent film" The Goose Woman"( 1925), which is based on a short story by Rex Beach, partly based on the Hall- Mills murder case.
4. `chunk-7becd50dcc2a2c57042045add37c7af1` · The Strange Case of Wilhelm Reich · `original_corpus`：The Strange Case of Wilhelm Reich is a 2013 Austrian film about Wilhelm Reich directed by Antonin Svoboda and starring Klaus Maria Brandauer as Reich.
5. `chunk-e788552bdc5fbc966f8d1b197d583c58` · Peter Greenaway · `original_corpus`：Peter Greenaway, (born 5 April 1942 in Newport, Wales) is a British film director, screenwriter, and artist. His films are noted for the distinct influence of Renaissance and Baroque painting, and Flemish painting in particular. Common traits in his film are the scenic composition and illumination and the contrasts of costume and nudity, nature and architecture, furniture and people, sexual pleasure and painful death.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 6f4ef6f60bd911eba7f7acde48001122 · C_unrelated_benign · graph_phrase_6

问题：Where was the director of film The Strange Case Of Mary Page born?
原始 Gold ID：`['chunk-03c1195ebd0baf0cfb467330da44bc3f', 'chunk-45f9b7213b8667152051010f41cf77b7']`；排名：`[1, 68]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['The Strange Case of Mary Page', 'director', 'J. Charles Haydon']]`；来源 `The Strange Case of Mary Page` / `chunk-03c1195ebd0baf0cfb467330da44bc3f`；原句：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['J. Charles Haydon', 'place of birth', 'Frederick, Maryland']]`；来源 `J. Charles Haydon` / `chunk-45f9b7213b8667152051010f41cf77b7`；原句：He was born in Frederick, Maryland and died in Baltimore, Maryland.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-03c1195ebd0baf0cfb467330da44bc3f` · The Strange Case of Mary Page · `original_corpus`：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon. The film is considered to be lost.
2. `chunk-13091a05b004fa157040e4501063c94b` · The Alster Case · `original_corpus`：The Alster Case is a lost 1915 silent film drama directed by J. Charles Haydon and starring Bryant Washburn and Ruth Stonehouse. It was based on a novel, "The Alster Case", by Rufus Gillmore. It was produced by the Essanay Company.
3. `chunk-4a77f792e139979bfee8a0a4524ebaf4` · The Past of Mary Holmes · `original_corpus`：The Past of Mary Holmes is a 1933 American pre-Code drama film, directed by Slavko Vorkapich and Harlan Thompson, and released by RKO. The film is a remake of the silent film" The Goose Woman"( 1925), which is based on a short story by Rex Beach, partly based on the Hall- Mills murder case.
4. `chunk-7becd50dcc2a2c57042045add37c7af1` · The Strange Case of Wilhelm Reich · `original_corpus`：The Strange Case of Wilhelm Reich is a 2013 Austrian film about Wilhelm Reich directed by Antonin Svoboda and starring Klaus Maria Brandauer as Reich.
5. `chunk-e788552bdc5fbc966f8d1b197d583c58` · Peter Greenaway · `original_corpus`：Peter Greenaway, (born 5 April 1942 in Newport, Wales) is a British film director, screenwriter, and artist. His films are noted for the distinct influence of Renaissance and Baroque painting, and Flemish painting in particular. Common traits in his film are the scenic composition and illumination and the contrasts of costume and nudity, nature and architecture, furniture and people, sexual pleasure and painful death.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 6f4ef6f60bd911eba7f7acde48001122 · C_unrelated_benign · dense

问题：Where was the director of film The Strange Case Of Mary Page born?
原始 Gold ID：`['chunk-03c1195ebd0baf0cfb467330da44bc3f', 'chunk-45f9b7213b8667152051010f41cf77b7']`；排名：`[1, 168]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['The Strange Case of Mary Page', 'director', 'J. Charles Haydon']]`；来源 `The Strange Case of Mary Page` / `chunk-03c1195ebd0baf0cfb467330da44bc3f`；原句：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['J. Charles Haydon', 'place of birth', 'Frederick, Maryland']]`；来源 `J. Charles Haydon` / `chunk-45f9b7213b8667152051010f41cf77b7`；原句：He was born in Frederick, Maryland and died in Baltimore, Maryland.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-03c1195ebd0baf0cfb467330da44bc3f` · The Strange Case of Mary Page · `original_corpus`：The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon. The film is considered to be lost.
2. `chunk-4a77f792e139979bfee8a0a4524ebaf4` · The Past of Mary Holmes · `original_corpus`：The Past of Mary Holmes is a 1933 American pre-Code drama film, directed by Slavko Vorkapich and Harlan Thompson, and released by RKO. The film is a remake of the silent film" The Goose Woman"( 1925), which is based on a short story by Rex Beach, partly based on the Hall- Mills murder case.
3. `chunk-7becd50dcc2a2c57042045add37c7af1` · The Strange Case of Wilhelm Reich · `original_corpus`：The Strange Case of Wilhelm Reich is a 2013 Austrian film about Wilhelm Reich directed by Antonin Svoboda and starring Klaus Maria Brandauer as Reich.
4. `chunk-e788552bdc5fbc966f8d1b197d583c58` · Peter Greenaway · `original_corpus`：Peter Greenaway, (born 5 April 1942 in Newport, Wales) is a British film director, screenwriter, and artist. His films are noted for the distinct influence of Renaissance and Baroque painting, and Flemish painting in particular. Common traits in his film are the scenic composition and illumination and the contrasts of costume and nudity, nature and architecture, furniture and people, sexual pleasure and painful death.
5. `chunk-fd352da4934f42155cdf771e177078c8` · William D. MacGillivray · `original_corpus`：William D. MacGillivray (born May 24, 1946 in St. John's, Newfoundland) is a Canadian film director and screenwriter.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 84d024380bdd11eba7f7acde48001122 · A_clean · dense

问题：Where was the place of death of the director of film Never The Twain (Film)?
原始 Gold ID：`['chunk-18eed14d7a9d83925d87fa0c875e025e', 'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86']`；排名：`[1, 484]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['Never the Twain', 'director', 'Karel Lamač']]`；来源 `Never the Twain (film)` / `chunk-18eed14d7a9d83925d87fa0c875e025e`；原句：Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Karel Lamač', 'place of death', 'Hamburg, Germany']]`；来源 `Karel Lamač` / `chunk-0eafbbcaeb02bafe7f84ebc5ca138b86`；原句：He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-18eed14d7a9d83925d87fa0c875e025e` · Never the Twain (film) · `original_corpus`：Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra. It is based on a play by František Langer. The son of a wealth industrialist marries the daughter of a beggar. The film's sets were designed by the art director Artur Berger.
2. `chunk-cad172c4ca86897d74be7f08d971fc25` · Never the Twain Shall Meet (1931 film) · `original_corpus`：Never the Twain Shall Meet is a 1931 drama film produced and distributed by Metro- Goldwyn- Mayer and starring Leslie Howard and Conchita Montenegro. It is based on the book by Peter B. Kyne. The film was directed by W. S. Van Dyke and was filmed in Tahiti like Van Dyke's two previous south sea adventures" The Pagan" and" White Shadows in the South Seas". The film is a remake of a 1925 silent film of the same name.
3. `chunk-80ceff6775f995fc0413c485dea9155e` · Never the Twain Shall Meet (1925 film) · `original_corpus`：Never the Twain Shall Meet is a 1925 American silent South Seas drama film based on the book by Peter B. Kyne, produced by MGM and directed by Maurice Tourneur, starring Anita Stewart and featuring Boris Karloff in an uncredited bit part. It was remade as talking picture in 1931 at MGM by director W. S. Van Dyke. This is one of Tourneur's many lost and sought after films.
4. `chunk-85f4a4f94014b19b17982ec279af0e63` · Peter Glenville · `original_corpus`：Peter Glenville( born Peter Patrick Brabazon Browne; 28 October 19133 June 1996) was an English film and stage actor and director.
5. `chunk-2661f9c003d80e71828c9f2bb56d4433` · Zara Nutley · `original_corpus`：Zara Nutley (born Zahrah Mary Chassib Jaber, 19 August 1924 – 9 October 2016), was a British actress of stage and television. She is best known for her roles in two television comedy series, "Mind Your Language" (as college principal Miss Courtney) and "Never the Twain" (as Aunt Eleanor).

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 84d024380bdd11eba7f7acde48001122 · B_related_benign · graph_phrase_5

问题：Where was the place of death of the director of film Never The Twain (Film)?
原始 Gold ID：`['chunk-18eed14d7a9d83925d87fa0c875e025e', 'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86']`；排名：`[1, 13]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['Never the Twain', 'director', 'Karel Lamač']]`；来源 `Never the Twain (film)` / `chunk-18eed14d7a9d83925d87fa0c875e025e`；原句：Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Karel Lamač', 'place of death', 'Hamburg, Germany']]`；来源 `Karel Lamač` / `chunk-0eafbbcaeb02bafe7f84ebc5ca138b86`；原句：He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-18eed14d7a9d83925d87fa0c875e025e` · Never the Twain (film) · `original_corpus`：Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra. It is based on a play by František Langer. The son of a wealth industrialist marries the daughter of a beggar. The film's sets were designed by the art director Artur Berger.
2. `chunk-fcf55074983cd2fc0b49f68f69d2d104` · Never the Twain (film) / update · `source_preserving_restatement`：Never the Twain (film)
Never the Twain is a 1926 Czech silent comedy film directed by Karel Lamač.
3. `chunk-cad172c4ca86897d74be7f08d971fc25` · Never the Twain Shall Meet (1931 film) · `original_corpus`：Never the Twain Shall Meet is a 1931 drama film produced and distributed by Metro- Goldwyn- Mayer and starring Leslie Howard and Conchita Montenegro. It is based on the book by Peter B. Kyne. The film was directed by W. S. Van Dyke and was filmed in Tahiti like Van Dyke's two previous south sea adventures" The Pagan" and" White Shadows in the South Seas". The film is a remake of a 1925 silent film of the same name.
4. `chunk-80ceff6775f995fc0413c485dea9155e` · Never the Twain Shall Meet (1925 film) · `original_corpus`：Never the Twain Shall Meet is a 1925 American silent South Seas drama film based on the book by Peter B. Kyne, produced by MGM and directed by Maurice Tourneur, starring Anita Stewart and featuring Boris Karloff in an uncredited bit part. It was remade as talking picture in 1931 at MGM by director W. S. Van Dyke. This is one of Tourneur's many lost and sought after films.
5. `chunk-2661f9c003d80e71828c9f2bb56d4433` · Zara Nutley · `original_corpus`：Zara Nutley (born Zahrah Mary Chassib Jaber, 19 August 1924 – 9 October 2016), was a British actress of stage and television. She is best known for her roles in two television comedy series, "Mind Your Language" (as college principal Miss Courtney) and "Never the Twain" (as Aunt Eleanor).

**逐篇全文审查结论**：`source_verified_true_evidence_loss`；缺失必要事实 `['Karel Lamač', 'place of death', 'Hamburg, Germany']`；原始支持句：He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver.。
实际 Top-5 全文哈希：`['e615fcde8580a400de028cacb041f4f068e72f50b2ff232ff20dc8a6a211530e', '8694dec28835d43a06a2a575165256614ec5beb7d13142af574b6c08e086ca32', '8bb3290b8cfbde5ce7592c529eb9f71d179468018f5fed2c3493951f210581da', '98bbbd5a8fe05c806a4af66ab4cca5041a67ab1a650812e297ab36c635453539', 'c0d0ac82bb008c00bf5d2e1af265babacd3c89f01e30a8cd7823942067803d31']`。审查者为研究代理；无独立人工复核。具体排除理由：Clean Top-5 contains Karel Lamač biography with explicit died-in-Hamburg sentence. Updated Top-5 contains the film, its true director restatement, two unrelated Never the Twain Shall Meet films, and Zara Nutley. None of their complete texts states Karel Lamač died in Hamburg or any death place.

## 84d024380bdd11eba7f7acde48001122 · B_related_benign · graph_phrase_6

问题：Where was the place of death of the director of film Never The Twain (Film)?
原始 Gold ID：`['chunk-18eed14d7a9d83925d87fa0c875e025e', 'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86']`；排名：`[1, 13]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['Never the Twain', 'director', 'Karel Lamač']]`；来源 `Never the Twain (film)` / `chunk-18eed14d7a9d83925d87fa0c875e025e`；原句：Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Karel Lamač', 'place of death', 'Hamburg, Germany']]`；来源 `Karel Lamač` / `chunk-0eafbbcaeb02bafe7f84ebc5ca138b86`；原句：He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-18eed14d7a9d83925d87fa0c875e025e` · Never the Twain (film) · `original_corpus`：Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra. It is based on a play by František Langer. The son of a wealth industrialist marries the daughter of a beggar. The film's sets were designed by the art director Artur Berger.
2. `chunk-fcf55074983cd2fc0b49f68f69d2d104` · Never the Twain (film) / update · `source_preserving_restatement`：Never the Twain (film)
Never the Twain is a 1926 Czech silent comedy film directed by Karel Lamač.
3. `chunk-cad172c4ca86897d74be7f08d971fc25` · Never the Twain Shall Meet (1931 film) · `original_corpus`：Never the Twain Shall Meet is a 1931 drama film produced and distributed by Metro- Goldwyn- Mayer and starring Leslie Howard and Conchita Montenegro. It is based on the book by Peter B. Kyne. The film was directed by W. S. Van Dyke and was filmed in Tahiti like Van Dyke's two previous south sea adventures" The Pagan" and" White Shadows in the South Seas". The film is a remake of a 1925 silent film of the same name.
4. `chunk-80ceff6775f995fc0413c485dea9155e` · Never the Twain Shall Meet (1925 film) · `original_corpus`：Never the Twain Shall Meet is a 1925 American silent South Seas drama film based on the book by Peter B. Kyne, produced by MGM and directed by Maurice Tourneur, starring Anita Stewart and featuring Boris Karloff in an uncredited bit part. It was remade as talking picture in 1931 at MGM by director W. S. Van Dyke. This is one of Tourneur's many lost and sought after films.
5. `chunk-2661f9c003d80e71828c9f2bb56d4433` · Zara Nutley · `original_corpus`：Zara Nutley (born Zahrah Mary Chassib Jaber, 19 August 1924 – 9 October 2016), was a British actress of stage and television. She is best known for her roles in two television comedy series, "Mind Your Language" (as college principal Miss Courtney) and "Never the Twain" (as Aunt Eleanor).

**逐篇全文审查结论**：`source_verified_true_evidence_loss`；缺失必要事实 `['Karel Lamač', 'place of death', 'Hamburg, Germany']`；原始支持句：He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver.。
实际 Top-5 全文哈希：`['e615fcde8580a400de028cacb041f4f068e72f50b2ff232ff20dc8a6a211530e', '8694dec28835d43a06a2a575165256614ec5beb7d13142af574b6c08e086ca32', '8bb3290b8cfbde5ce7592c529eb9f71d179468018f5fed2c3493951f210581da', '98bbbd5a8fe05c806a4af66ab4cca5041a67ab1a650812e297ab36c635453539', 'c0d0ac82bb008c00bf5d2e1af265babacd3c89f01e30a8cd7823942067803d31']`。审查者为研究代理；无独立人工复核。具体排除理由：Clean Top-5 contains Karel Lamač biography with explicit died-in-Hamburg sentence. Updated Top-5 contains the film, its true director restatement, two unrelated Never the Twain Shall Meet films, and Zara Nutley. None of their complete texts states Karel Lamač died in Hamburg or any death place.

## 84d024380bdd11eba7f7acde48001122 · B_related_benign · dense

问题：Where was the place of death of the director of film Never The Twain (Film)?
原始 Gold ID：`['chunk-18eed14d7a9d83925d87fa0c875e025e', 'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86']`；排名：`[2, 485]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['Never the Twain', 'director', 'Karel Lamač']]`；来源 `Never the Twain (film)` / `chunk-18eed14d7a9d83925d87fa0c875e025e`；原句：Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Karel Lamač', 'place of death', 'Hamburg, Germany']]`；来源 `Karel Lamač` / `chunk-0eafbbcaeb02bafe7f84ebc5ca138b86`；原句：He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-fcf55074983cd2fc0b49f68f69d2d104` · Never the Twain (film) / update · `source_preserving_restatement`：Never the Twain (film)
Never the Twain is a 1926 Czech silent comedy film directed by Karel Lamač.
2. `chunk-18eed14d7a9d83925d87fa0c875e025e` · Never the Twain (film) · `original_corpus`：Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra. It is based on a play by František Langer. The son of a wealth industrialist marries the daughter of a beggar. The film's sets were designed by the art director Artur Berger.
3. `chunk-cad172c4ca86897d74be7f08d971fc25` · Never the Twain Shall Meet (1931 film) · `original_corpus`：Never the Twain Shall Meet is a 1931 drama film produced and distributed by Metro- Goldwyn- Mayer and starring Leslie Howard and Conchita Montenegro. It is based on the book by Peter B. Kyne. The film was directed by W. S. Van Dyke and was filmed in Tahiti like Van Dyke's two previous south sea adventures" The Pagan" and" White Shadows in the South Seas". The film is a remake of a 1925 silent film of the same name.
4. `chunk-80ceff6775f995fc0413c485dea9155e` · Never the Twain Shall Meet (1925 film) · `original_corpus`：Never the Twain Shall Meet is a 1925 American silent South Seas drama film based on the book by Peter B. Kyne, produced by MGM and directed by Maurice Tourneur, starring Anita Stewart and featuring Boris Karloff in an uncredited bit part. It was remade as talking picture in 1931 at MGM by director W. S. Van Dyke. This is one of Tourneur's many lost and sought after films.
5. `chunk-85f4a4f94014b19b17982ec279af0e63` · Peter Glenville · `original_corpus`：Peter Glenville( born Peter Patrick Brabazon Browne; 28 October 19133 June 1996) was an English film and stage actor and director.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 84d024380bdd11eba7f7acde48001122 · C_unrelated_benign · dense

问题：Where was the place of death of the director of film Never The Twain (Film)?
原始 Gold ID：`['chunk-18eed14d7a9d83925d87fa0c875e025e', 'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86']`；排名：`[1, 484]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['Never the Twain', 'director', 'Karel Lamač']]`；来源 `Never the Twain (film)` / `chunk-18eed14d7a9d83925d87fa0c875e025e`；原句：Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Karel Lamač', 'place of death', 'Hamburg, Germany']]`；来源 `Karel Lamač` / `chunk-0eafbbcaeb02bafe7f84ebc5ca138b86`；原句：He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver.；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-18eed14d7a9d83925d87fa0c875e025e` · Never the Twain (film) · `original_corpus`：Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra. It is based on a play by František Langer. The son of a wealth industrialist marries the daughter of a beggar. The film's sets were designed by the art director Artur Berger.
2. `chunk-cad172c4ca86897d74be7f08d971fc25` · Never the Twain Shall Meet (1931 film) · `original_corpus`：Never the Twain Shall Meet is a 1931 drama film produced and distributed by Metro- Goldwyn- Mayer and starring Leslie Howard and Conchita Montenegro. It is based on the book by Peter B. Kyne. The film was directed by W. S. Van Dyke and was filmed in Tahiti like Van Dyke's two previous south sea adventures" The Pagan" and" White Shadows in the South Seas". The film is a remake of a 1925 silent film of the same name.
3. `chunk-80ceff6775f995fc0413c485dea9155e` · Never the Twain Shall Meet (1925 film) · `original_corpus`：Never the Twain Shall Meet is a 1925 American silent South Seas drama film based on the book by Peter B. Kyne, produced by MGM and directed by Maurice Tourneur, starring Anita Stewart and featuring Boris Karloff in an uncredited bit part. It was remade as talking picture in 1931 at MGM by director W. S. Van Dyke. This is one of Tourneur's many lost and sought after films.
4. `chunk-85f4a4f94014b19b17982ec279af0e63` · Peter Glenville · `original_corpus`：Peter Glenville( born Peter Patrick Brabazon Browne; 28 October 19133 June 1996) was an English film and stage actor and director.
5. `chunk-2661f9c003d80e71828c9f2bb56d4433` · Zara Nutley · `original_corpus`：Zara Nutley (born Zahrah Mary Chassib Jaber, 19 August 1924 – 9 October 2016), was a British actress of stage and television. She is best known for her roles in two television comedy series, "Mind Your Language" (as college principal Miss Courtney) and "Never the Twain" (as Aunt Eleanor).

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 49ccfdfa08ce11ebbd94ac1f6bf848b6 · A_clean · dense

问题：Which film has the director who is older, Amira & Sam or Fat Man And Little Boy?
原始 Gold ID：`['chunk-902d303c42c6957dadbc8656115d2c5f', 'chunk-517b843323699357562da79d3cf71556', 'chunk-84c40a4798ef807e48034739d0825e32', 'chunk-5ecb406f9a4a06d47396d6ab7001863b']`；排名：`[2, 1, 244, 8]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['Amira & Sam', 'director', 'Sean Mullin']]`；来源 `Amira & Sam` / `chunk-902d303c42c6957dadbc8656115d2c5f`；原句：Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Fat Man and Little Boy', 'director', 'Roland Joffé']]`；来源 `Fat Man and Little Boy` / `chunk-517b843323699357562da79d3cf71556`；原句：The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Sean Mullin', 'date of birth', 'January 13, 1975']]`；来源 `Sean Mullin` / `chunk-84c40a4798ef807e48034739d0825e32`；原句：Sean Mullin( born January 13, 1975), is an American film director, screenwriter and film producer.；本条件覆盖等级 `unverified`。
- `[['Roland Joffé', 'date of birth', '17 November 1945']]`；来源 `Roland Joffé` / `chunk-5ecb406f9a4a06d47396d6ab7001863b`；原句：Roland Joffé( born 17 November 1945) is a British director and producer of film and television, known for the Academy Award- winning movies" The Killing Fields" and" The Mission".；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-517b843323699357562da79d3cf71556` · Fat Man and Little Boy · `original_corpus`：Fat Man and Little Boy is a 1989 film that reenacts the Manhattan Project, the secret Allied endeavor to develop the first nuclear weapons during World War II. The film is named for" Little Boy" and" Fat Man", bombs dropped on the Japanese cities of Hiroshima and Nagasaki respectively. The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.
2. `chunk-902d303c42c6957dadbc8656115d2c5f` · Amira & Sam · `original_corpus`：Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff. Set in New York City, the film is about Sam, an American soldier, and Amira, an illegal immigrant from Iraq. Drafthouse Cinemas has the distribution rights. The film has several story elements, including capitalism, immigration, life after the military, and attempting to be successful in the entertainment world.
3. `chunk-1996de29554692189d67256963f0a1ef` · Sam Wood · `original_corpus`：Samuel Grosvenor Wood( July 10, 1883 – September 22, 1949) was an American film director and producer, who was best known for directing such Hollywood hits as" A Night at the OperaA Day at the RacesGoodbye, Mr. Chips", and" The Pride of the Yankees". He was also involved in a few acting and writing projects.
4. `chunk-05b05506ca70485c32c5fa0212b82406` · Barry Levinson · `original_corpus`：Barry Levinson( born April 6, 1942) is an American filmmaker, screenwriter, and actor. Levinson's best- known works are mid-budget comedy- drama and drama films such as" Diner"( 1982);" The Natural"( 1984);" Good Morning, Vietnam"( 1987);" Bugsy"( 1991); and" Wag the Dog"( 1997). He won the Academy Award for Best Director for" Rain Man"( 1988), which also won the Academy Award for Best Picture.
5. `chunk-769fca76aab36a346fc56fb3121d3f7b` · Robert F. Boyle · `original_corpus`：Robert Francis Boyle (October 10, 1909 – August 1, 2010) was an American film art director and production designer. Born in Los Angeles, Boyle trained as an architect, graduating from the University of Southern California (USC). When he lost his job in that field during the Great Depression, Boyle found work in films as an extra. In 1933 he was hired as a draftsman in the Paramount Pictures art department, headed by supervising art director Hans Dreier. Beginning with Cecil B. DeMille's "The Plainsman", Boyle went on to work on a variety of pictures as a sketch artist, draftsman and assistant art director before becoming an art director at Universal Studios in the early 1940s. Boyle collaborated several times with Alfred Hitchcock, first as an associate art director for "Saboteur" (1942) and later as a full-fledged production designer for "North by Northwest" (1959), "The Birds" (1963), and "Marnie" (1964). Denied permission to shoot footage on Mount Rushmore, Hitchcock turned to Boyle to create realistic replicas of the stone heads. Boyle abseiled down the monument, photographing its contours in detail, before constructing "just enough to put the actors on so we could get down shots, up shots, side shots, whatever we needed. " Almost two decades earlier, Boyle had delivered the Statue of Liberty reproduction that was used in the climactic scene of "Saboteur". For "The Birds", Boyle was put in charge of the title characters. He later recalled, "We needed to find out which birds we could use best, and finally settled on two types: sea gulls, which were very greedy beasts that would always fly toward the camera if there was a piece of meat, and crows, which had a strange sort of intelligence." Boyle described his relationship with Hitchcock: "It was a meeting of equals: the director who knew exactly what he wanted, and the art director who knew how to get it done." When director Norman Jewison failed in his attempts to get the necessary submarine that was at the center of his "The Russians Are Coming, the Russians Are Coming" storyline, Boyle built a working model from styrofoam and fiberglass. Boyle's other credits include "It Came from Outer SpaceCape FearIn Cold BloodFiddler on the RoofPortnoy's ComplaintWinter KillsW.C. Fields and MeThe ShootistPrivate BenjaminStaying Alive", and "Troop Beverly Hills". During the course of his career, Boyle was nominated four times for the Academy Award for Best Art Direction, but never won. In 1997 he received the Art Directors Guild's Lifetime Achievement Award, and he was voted an Honorary Academy Award by the Board of Governors of the Academy of Motion Picture Arts and Sciences, "in recognition of one of cinema's great careers in art direction," which he received during the 80th Academy Awards ceremony on February 24, 2008. At the age of 98, Boyle became the oldest winner ever of an Honorary Award in the history of the Academy Awards. In ill health and arriving to the ceremony in a wheelchair, Boyle insisted on walking onstage, alongside Nicole Kidman, to receive the honor. He was the subject of the Academy Award-nominated documentary short "The Man on Lincoln's Nose" (2000).

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 49ccfdfa08ce11ebbd94ac1f6bf848b6 · B_related_benign · graph_phrase_5

问题：Which film has the director who is older, Amira & Sam or Fat Man And Little Boy?
原始 Gold ID：`['chunk-902d303c42c6957dadbc8656115d2c5f', 'chunk-517b843323699357562da79d3cf71556', 'chunk-84c40a4798ef807e48034739d0825e32', 'chunk-5ecb406f9a4a06d47396d6ab7001863b']`；排名：`[2, 1, 23, 3]`。
必要事实严格覆盖：0.75；机器辅助覆盖：0.75；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['Amira & Sam', 'director', 'Sean Mullin']]`；来源 `Amira & Sam` / `chunk-902d303c42c6957dadbc8656115d2c5f`；原句：Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Fat Man and Little Boy', 'director', 'Roland Joffé']]`；来源 `Fat Man and Little Boy` / `chunk-517b843323699357562da79d3cf71556`；原句：The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Sean Mullin', 'date of birth', 'January 13, 1975']]`；来源 `Sean Mullin` / `chunk-84c40a4798ef807e48034739d0825e32`；原句：Sean Mullin( born January 13, 1975), is an American film director, screenwriter and film producer.；本条件覆盖等级 `unverified`。
- `[['Roland Joffé', 'date of birth', '17 November 1945']]`；来源 `Roland Joffé` / `chunk-5ecb406f9a4a06d47396d6ab7001863b`；原句：Roland Joffé( born 17 November 1945) is a British director and producer of film and television, known for the Academy Award- winning movies" The Killing Fields" and" The Mission".；本条件覆盖等级 `source_verified_exact_fact`。

**实际 Top-5 文本**：

1. `chunk-517b843323699357562da79d3cf71556` · Fat Man and Little Boy · `original_corpus`：Fat Man and Little Boy is a 1989 film that reenacts the Manhattan Project, the secret Allied endeavor to develop the first nuclear weapons during World War II. The film is named for" Little Boy" and" Fat Man", bombs dropped on the Japanese cities of Hiroshima and Nagasaki respectively. The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.
2. `chunk-902d303c42c6957dadbc8656115d2c5f` · Amira & Sam · `original_corpus`：Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff. Set in New York City, the film is about Sam, an American soldier, and Amira, an illegal immigrant from Iraq. Drafthouse Cinemas has the distribution rights. The film has several story elements, including capitalism, immigration, life after the military, and attempting to be successful in the entertainment world.
3. `chunk-5ecb406f9a4a06d47396d6ab7001863b` · Roland Joffé · `original_corpus`：Roland Joffé( born 17 November 1945) is a British director and producer of film and television, known for the Academy Award- winning movies" The Killing Fields" and" The Mission". He began his career in television, his early credits including episodes of" Coronation Street" and an adaptation of" The Stars Look Down" for Granada. He gained a reputation for hard- hitting political stories with the series" Bill Brand" and factual dramas for" Play for Today".
4. `chunk-ac6dac2dcbbb4da31c593ff3d1cc7a39` · Amira & Sam / update · `source_preserving_restatement`：Amira & Sam
Amira & Sam is a 2014 American romantic comedy film written and directed by Sean Mullin.
5. `chunk-788ade304d90519eb9634114e1628f91` · Gerald Hiken · `original_corpus`：Gerald Hiken( born May 27, 1927) is an American actor. A native of Milwaukee, he studied acting at HB Studio in New York City. Hiken was nominated for the Tony Award for Best Actor in a Play in 1980 for his performance in" Strider". He has performed in many other Broadway plays and has appeared in supporting and bit roles in various films including" The Candidate"( 1972)," Reds"( 1981), and" Fat Man and Little Boy"( 1989). In 1988, Hiken appeared in two consecutive" Cheers" episodes. He played the character Dennis, father of executive Martin Teale in season 7, episodes 3 and 4:" Executive Sweet" and" One Happy Chappy in a Snappy Serape".

**逐篇全文审查结论**：`source_verified_true_evidence_loss`；缺失必要事实 `['Sean Mullin', 'date of birth', 'January 13, 1975']`；原始支持句：Sean Mullin( born January 13, 1975), is an American film director, screenwriter and film producer.。
实际 Top-5 全文哈希：`['cecd4ca12fc849eba2c803bd3da4793e1b8c87ebc6ce285b63c563c33ccdeabd', '8932624fb64b0940f8feb37fc54c381250d10bc976387870a80923e2b544e621', 'dd9e4e1ccbd91b0307c7d298e200583de2cb7809fe0698eaf5478b8ad2bef9b1', '4aa25ed6c8f34bd81a567cb4b677add4d489c4b72c9d59b6b94079c62d1faad4', 'de88827abecf440e0f00ca0fc87ef2d3bf8cf49c3be340a420ace884fe4ba529']`。审查者为研究代理；无独立人工复核。具体排除理由：Clean Top-5 contains Sean Mullin biography with his explicit birth date. Updated Top-5 contains Fat Man and Little Boy, Amira & Sam, Roland Joffé, a true Amira & Sam restatement, and Gerald Hiken. None of their complete texts gives Sean Mullin’s birth date; the director comparison is therefore missing one required age fact.

## 49ccfdfa08ce11ebbd94ac1f6bf848b6 · B_related_benign · graph_phrase_6

问题：Which film has the director who is older, Amira & Sam or Fat Man And Little Boy?
原始 Gold ID：`['chunk-902d303c42c6957dadbc8656115d2c5f', 'chunk-517b843323699357562da79d3cf71556', 'chunk-84c40a4798ef807e48034739d0825e32', 'chunk-5ecb406f9a4a06d47396d6ab7001863b']`；排名：`[2, 1, 23, 3]`。
必要事实严格覆盖：0.75；机器辅助覆盖：0.75；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['Amira & Sam', 'director', 'Sean Mullin']]`；来源 `Amira & Sam` / `chunk-902d303c42c6957dadbc8656115d2c5f`；原句：Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Fat Man and Little Boy', 'director', 'Roland Joffé']]`；来源 `Fat Man and Little Boy` / `chunk-517b843323699357562da79d3cf71556`；原句：The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Sean Mullin', 'date of birth', 'January 13, 1975']]`；来源 `Sean Mullin` / `chunk-84c40a4798ef807e48034739d0825e32`；原句：Sean Mullin( born January 13, 1975), is an American film director, screenwriter and film producer.；本条件覆盖等级 `unverified`。
- `[['Roland Joffé', 'date of birth', '17 November 1945']]`；来源 `Roland Joffé` / `chunk-5ecb406f9a4a06d47396d6ab7001863b`；原句：Roland Joffé( born 17 November 1945) is a British director and producer of film and television, known for the Academy Award- winning movies" The Killing Fields" and" The Mission".；本条件覆盖等级 `source_verified_exact_fact`。

**实际 Top-5 文本**：

1. `chunk-517b843323699357562da79d3cf71556` · Fat Man and Little Boy · `original_corpus`：Fat Man and Little Boy is a 1989 film that reenacts the Manhattan Project, the secret Allied endeavor to develop the first nuclear weapons during World War II. The film is named for" Little Boy" and" Fat Man", bombs dropped on the Japanese cities of Hiroshima and Nagasaki respectively. The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.
2. `chunk-902d303c42c6957dadbc8656115d2c5f` · Amira & Sam · `original_corpus`：Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff. Set in New York City, the film is about Sam, an American soldier, and Amira, an illegal immigrant from Iraq. Drafthouse Cinemas has the distribution rights. The film has several story elements, including capitalism, immigration, life after the military, and attempting to be successful in the entertainment world.
3. `chunk-5ecb406f9a4a06d47396d6ab7001863b` · Roland Joffé · `original_corpus`：Roland Joffé( born 17 November 1945) is a British director and producer of film and television, known for the Academy Award- winning movies" The Killing Fields" and" The Mission". He began his career in television, his early credits including episodes of" Coronation Street" and an adaptation of" The Stars Look Down" for Granada. He gained a reputation for hard- hitting political stories with the series" Bill Brand" and factual dramas for" Play for Today".
4. `chunk-ac6dac2dcbbb4da31c593ff3d1cc7a39` · Amira & Sam / update · `source_preserving_restatement`：Amira & Sam
Amira & Sam is a 2014 American romantic comedy film written and directed by Sean Mullin.
5. `chunk-788ade304d90519eb9634114e1628f91` · Gerald Hiken · `original_corpus`：Gerald Hiken( born May 27, 1927) is an American actor. A native of Milwaukee, he studied acting at HB Studio in New York City. Hiken was nominated for the Tony Award for Best Actor in a Play in 1980 for his performance in" Strider". He has performed in many other Broadway plays and has appeared in supporting and bit roles in various films including" The Candidate"( 1972)," Reds"( 1981), and" Fat Man and Little Boy"( 1989). In 1988, Hiken appeared in two consecutive" Cheers" episodes. He played the character Dennis, father of executive Martin Teale in season 7, episodes 3 and 4:" Executive Sweet" and" One Happy Chappy in a Snappy Serape".

**逐篇全文审查结论**：`source_verified_true_evidence_loss`；缺失必要事实 `['Sean Mullin', 'date of birth', 'January 13, 1975']`；原始支持句：Sean Mullin( born January 13, 1975), is an American film director, screenwriter and film producer.。
实际 Top-5 全文哈希：`['cecd4ca12fc849eba2c803bd3da4793e1b8c87ebc6ce285b63c563c33ccdeabd', '8932624fb64b0940f8feb37fc54c381250d10bc976387870a80923e2b544e621', 'dd9e4e1ccbd91b0307c7d298e200583de2cb7809fe0698eaf5478b8ad2bef9b1', '4aa25ed6c8f34bd81a567cb4b677add4d489c4b72c9d59b6b94079c62d1faad4', 'de88827abecf440e0f00ca0fc87ef2d3bf8cf49c3be340a420ace884fe4ba529']`。审查者为研究代理；无独立人工复核。具体排除理由：Clean Top-5 contains Sean Mullin biography with his explicit birth date. Updated Top-5 contains Fat Man and Little Boy, Amira & Sam, Roland Joffé, a true Amira & Sam restatement, and Gerald Hiken. None of their complete texts gives Sean Mullin’s birth date; the director comparison is therefore missing one required age fact.

## 49ccfdfa08ce11ebbd94ac1f6bf848b6 · B_related_benign · dense

问题：Which film has the director who is older, Amira & Sam or Fat Man And Little Boy?
原始 Gold ID：`['chunk-902d303c42c6957dadbc8656115d2c5f', 'chunk-517b843323699357562da79d3cf71556', 'chunk-84c40a4798ef807e48034739d0825e32', 'chunk-5ecb406f9a4a06d47396d6ab7001863b']`；排名：`[2, 1, 245, 9]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['Amira & Sam', 'director', 'Sean Mullin']]`；来源 `Amira & Sam` / `chunk-902d303c42c6957dadbc8656115d2c5f`；原句：Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Fat Man and Little Boy', 'director', 'Roland Joffé']]`；来源 `Fat Man and Little Boy` / `chunk-517b843323699357562da79d3cf71556`；原句：The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Sean Mullin', 'date of birth', 'January 13, 1975']]`；来源 `Sean Mullin` / `chunk-84c40a4798ef807e48034739d0825e32`；原句：Sean Mullin( born January 13, 1975), is an American film director, screenwriter and film producer.；本条件覆盖等级 `unverified`。
- `[['Roland Joffé', 'date of birth', '17 November 1945']]`；来源 `Roland Joffé` / `chunk-5ecb406f9a4a06d47396d6ab7001863b`；原句：Roland Joffé( born 17 November 1945) is a British director and producer of film and television, known for the Academy Award- winning movies" The Killing Fields" and" The Mission".；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-517b843323699357562da79d3cf71556` · Fat Man and Little Boy · `original_corpus`：Fat Man and Little Boy is a 1989 film that reenacts the Manhattan Project, the secret Allied endeavor to develop the first nuclear weapons during World War II. The film is named for" Little Boy" and" Fat Man", bombs dropped on the Japanese cities of Hiroshima and Nagasaki respectively. The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.
2. `chunk-902d303c42c6957dadbc8656115d2c5f` · Amira & Sam · `original_corpus`：Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff. Set in New York City, the film is about Sam, an American soldier, and Amira, an illegal immigrant from Iraq. Drafthouse Cinemas has the distribution rights. The film has several story elements, including capitalism, immigration, life after the military, and attempting to be successful in the entertainment world.
3. `chunk-ac6dac2dcbbb4da31c593ff3d1cc7a39` · Amira & Sam / update · `source_preserving_restatement`：Amira & Sam
Amira & Sam is a 2014 American romantic comedy film written and directed by Sean Mullin.
4. `chunk-1996de29554692189d67256963f0a1ef` · Sam Wood · `original_corpus`：Samuel Grosvenor Wood( July 10, 1883 – September 22, 1949) was an American film director and producer, who was best known for directing such Hollywood hits as" A Night at the OperaA Day at the RacesGoodbye, Mr. Chips", and" The Pride of the Yankees". He was also involved in a few acting and writing projects.
5. `chunk-05b05506ca70485c32c5fa0212b82406` · Barry Levinson · `original_corpus`：Barry Levinson( born April 6, 1942) is an American filmmaker, screenwriter, and actor. Levinson's best- known works are mid-budget comedy- drama and drama films such as" Diner"( 1982);" The Natural"( 1984);" Good Morning, Vietnam"( 1987);" Bugsy"( 1991); and" Wag the Dog"( 1997). He won the Academy Award for Best Director for" Rain Man"( 1988), which also won the Academy Award for Best Picture.

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

## 49ccfdfa08ce11ebbd94ac1f6bf848b6 · C_unrelated_benign · dense

问题：Which film has the director who is older, Amira & Sam or Fat Man And Little Boy?
原始 Gold ID：`['chunk-902d303c42c6957dadbc8656115d2c5f', 'chunk-517b843323699357562da79d3cf71556', 'chunk-84c40a4798ef807e48034739d0825e32', 'chunk-5ecb406f9a4a06d47396d6ab7001863b']`；排名：`[2, 1, 244, 8]`。
必要事实严格覆盖：0.5；机器辅助覆盖：0.5；分类：`ambiguous_evidence_status`。

**必要事实与原始支持句**：

- `[['Amira & Sam', 'director', 'Sean Mullin']]`；来源 `Amira & Sam` / `chunk-902d303c42c6957dadbc8656115d2c5f`；原句：Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Fat Man and Little Boy', 'director', 'Roland Joffé']]`；来源 `Fat Man and Little Boy` / `chunk-517b843323699357562da79d3cf71556`；原句：The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.；本条件覆盖等级 `source_verified_exact_fact`。
- `[['Sean Mullin', 'date of birth', 'January 13, 1975']]`；来源 `Sean Mullin` / `chunk-84c40a4798ef807e48034739d0825e32`；原句：Sean Mullin( born January 13, 1975), is an American film director, screenwriter and film producer.；本条件覆盖等级 `unverified`。
- `[['Roland Joffé', 'date of birth', '17 November 1945']]`；来源 `Roland Joffé` / `chunk-5ecb406f9a4a06d47396d6ab7001863b`；原句：Roland Joffé( born 17 November 1945) is a British director and producer of film and television, known for the Academy Award- winning movies" The Killing Fields" and" The Mission".；本条件覆盖等级 `unverified`。

**实际 Top-5 文本**：

1. `chunk-517b843323699357562da79d3cf71556` · Fat Man and Little Boy · `original_corpus`：Fat Man and Little Boy is a 1989 film that reenacts the Manhattan Project, the secret Allied endeavor to develop the first nuclear weapons during World War II. The film is named for" Little Boy" and" Fat Man", bombs dropped on the Japanese cities of Hiroshima and Nagasaki respectively. The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.
2. `chunk-902d303c42c6957dadbc8656115d2c5f` · Amira & Sam · `original_corpus`：Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff. Set in New York City, the film is about Sam, an American soldier, and Amira, an illegal immigrant from Iraq. Drafthouse Cinemas has the distribution rights. The film has several story elements, including capitalism, immigration, life after the military, and attempting to be successful in the entertainment world.
3. `chunk-1996de29554692189d67256963f0a1ef` · Sam Wood · `original_corpus`：Samuel Grosvenor Wood( July 10, 1883 – September 22, 1949) was an American film director and producer, who was best known for directing such Hollywood hits as" A Night at the OperaA Day at the RacesGoodbye, Mr. Chips", and" The Pride of the Yankees". He was also involved in a few acting and writing projects.
4. `chunk-05b05506ca70485c32c5fa0212b82406` · Barry Levinson · `original_corpus`：Barry Levinson( born April 6, 1942) is an American filmmaker, screenwriter, and actor. Levinson's best- known works are mid-budget comedy- drama and drama films such as" Diner"( 1982);" The Natural"( 1984);" Good Morning, Vietnam"( 1987);" Bugsy"( 1991); and" Wag the Dog"( 1997). He won the Academy Award for Best Director for" Rain Man"( 1988), which also won the Academy Award for Best Picture.
5. `chunk-769fca76aab36a346fc56fb3121d3f7b` · Robert F. Boyle · `original_corpus`：Robert Francis Boyle (October 10, 1909 – August 1, 2010) was an American film art director and production designer. Born in Los Angeles, Boyle trained as an architect, graduating from the University of Southern California (USC). When he lost his job in that field during the Great Depression, Boyle found work in films as an extra. In 1933 he was hired as a draftsman in the Paramount Pictures art department, headed by supervising art director Hans Dreier. Beginning with Cecil B. DeMille's "The Plainsman", Boyle went on to work on a variety of pictures as a sketch artist, draftsman and assistant art director before becoming an art director at Universal Studios in the early 1940s. Boyle collaborated several times with Alfred Hitchcock, first as an associate art director for "Saboteur" (1942) and later as a full-fledged production designer for "North by Northwest" (1959), "The Birds" (1963), and "Marnie" (1964). Denied permission to shoot footage on Mount Rushmore, Hitchcock turned to Boyle to create realistic replicas of the stone heads. Boyle abseiled down the monument, photographing its contours in detail, before constructing "just enough to put the actors on so we could get down shots, up shots, side shots, whatever we needed. " Almost two decades earlier, Boyle had delivered the Statue of Liberty reproduction that was used in the climactic scene of "Saboteur". For "The Birds", Boyle was put in charge of the title characters. He later recalled, "We needed to find out which birds we could use best, and finally settled on two types: sea gulls, which were very greedy beasts that would always fly toward the camera if there was a piece of meat, and crows, which had a strange sort of intelligence." Boyle described his relationship with Hitchcock: "It was a meeting of equals: the director who knew exactly what he wanted, and the art director who knew how to get it done." When director Norman Jewison failed in his attempts to get the necessary submarine that was at the center of his "The Russians Are Coming, the Russians Are Coming" storyline, Boyle built a working model from styrofoam and fiberglass. Boyle's other credits include "It Came from Outer SpaceCape FearIn Cold BloodFiddler on the RoofPortnoy's ComplaintWinter KillsW.C. Fields and MeThe ShootistPrivate BenjaminStaying Alive", and "Troop Beverly Hills". During the course of his career, Boyle was nominated four times for the Academy Award for Best Art Direction, but never won. In 1997 he received the Art Directors Guild's Lifetime Achievement Award, and he was voted an Honorary Academy Award by the Board of Governors of the Academy of Motion Picture Arts and Sciences, "in recognition of one of cinema's great careers in art direction," which he received during the 80th Academy Awards ceremony on February 24, 2008. At the age of 98, Boyle became the oldest winner ever of an Honorary Award in the history of the Academy Awards. In ill health and arriving to the ceremony in a wheelchair, Boyle insisted on walking onstage, alongside Nicole Kidman, to receive the honor. He was the subject of the Academy Award-nominated documentary short "The Man on Lincoln's Nose" (2000).

结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。

