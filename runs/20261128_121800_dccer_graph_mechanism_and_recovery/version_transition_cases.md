# 同题结果变化案例

仅解释已完成配对；不据此改算法或选择正式题集。列出所有已观察目标命中差异，包含增益和退化，不是抽取成功样本。

## 08de5d000baf11ebab90acde48001122

Who is the paternal grandmother of John Iii, Duke Of Cleves?

目标关系：DIFFERENT_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | Maria | Elizabeth of Nevers. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | Maria | Maria of Jülich-Berg. | 0 | 0 | 4 | 0 | NativeGraphPPR |
| graph_v5 | C2 | Maria | Maria of Jülich-Berg. | 0 | 0 | 3 | 0 | NativeGraphPPR |
| graph_source | C0 | Maria, Duchess of Julich-Berg | Elizabeth of Nevers. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 | Maria, Duchess of Julich-Berg | Maria, Duchess of Jülich-Berg. | 0 | 1 | 4 | 0 | NativeGraphPPR |
| graph_source | C2 | Maria, Duchess of Julich-Berg | Maria, Duchess of Jülich-Berg. | 0 | 1 | 3 | 0 | NativeGraphPPR |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## 11b996700bdb11eba7f7acde48001122

Which award the director of film The Seagull (2018 Film) won?

目标关系：DIFFERENT_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | Award for "Caché" at the 2005 Cannes Film Festival | Tony Award for Best Direction of a Musical. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | Award for "Caché" at the 2005 Cannes Film Festival | Tony Award for Best Direction of a Musical (2007). | 0 | 0 | 2 | 1 | NativeGraphPPR |
| graph_v5 | C2 | Award for "Caché" at the 2005 Cannes Film Festival | Tony Award for Best Direction of a Musical (2007). | 0 | 0 | 2 | 1 | NativeGraphPPR |
| graph_source | C0 | Best Director Award for "Caché" at the 2005 Cannes Film Festival | Tony Award for Best Direction of a Musical. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 | Best Director Award for "Caché" at the 2005 Cannes Film Festival | Tony Award for Best Direction of a Musical (2007). | 0 | 0 | 3 | 1 | NativeGraphPPR |
| graph_source | C2 | Best Director Award for "Caché" at the 2005 Cannes Film Festival | Best Director Award for "Caché" at the 2005 Cannes Film Festival. | 0 | 1 | 2 | 1 | NativeGraphPPR |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## 2b8703320bde11eba7f7acde48001122

Who is the father of the composer of song Ett Gammalt Fult Och Elakt Troll Det Var En Gång?

目标关系：FROZEN_SEMANTIC_SAME。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | torkel korling | August Körling. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | torkel korling | August Körling. | 1 | 0 | 3 | 1 | NativeGraphPPR |
| graph_v5 | C2 | torkel korling | August Körling. | 1 | 0 | 1 | 1 | NativeGraphPPR |
| graph_source | C0 | Torkel Korling | August Körling. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 | Torkel Korling | August Körling. | 1 | 0 | 3 | 1 | NativeGraphPPR |
| graph_source | C2 | Torkel Korling | Torkel Korling. | 0 | 1 | 1 | 1 | NativeGraphPPR |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## 2d2531300bdb11eba7f7acde48001122

Who is the child of the director of film Love Affair (Unreleased Film)?

目标关系：UNDEFINED_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | H | Alia Bhatt. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | H | Alia Bhatt. | 1 | 0 | 6 | 0 | NativeGraphPPR |
| graph_v5 | C2 | H | H. | 0 | 1 | 3 | 0 | NativeGraphPPR |
| graph_source | C0 |  | Alia Bhatt. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 |  | Alia Bhatt. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C2 |  | Alia Bhatt. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## 36a710500bb011ebab90acde48001122

Who is John Lyon, 3Rd Lord Glamis's paternal grandfather?

目标关系：UNDEFINED_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | john lyon 4th lord glamis | Sir John Lyon of Glamis. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | john lyon 4th lord glamis | Sir John Lyon of Glamis. | 1 | 0 | 7 | 1 | NativeGraphPPR |
| graph_v5 | C2 | john lyon 4th lord glamis | John Lyon, 4th Lord Glamis. | 0 | 1 | 1 | 0 | NativeGraphPPR |
| graph_source | C0 |  | Sir John Lyon of Glamis. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 |  | Sir John Lyon of Glamis. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C2 |  | Sir John Lyon of Glamis. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## 510b4f140bd911eba7f7acde48001122

Who is the father of the director of film At The Heart Of Gold: Inside The Usa Gymnastics Scandal?

目标关系：DIFFERENT_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | Philip Kaufman | David Carr. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | Philip Kaufman | David Carr. | 1 | 0 | 3 | 1 | NativeGraphPPR |
| graph_v5 | C2 | Philip Kaufman | Philip Kaufman. | 0 | 1 | 2 | 1 | NativeGraphPPR |
| graph_source | C0 | filmmaker Philip Kaufman | David Carr. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 | filmmaker Philip Kaufman | David Carr. | 1 | 0 | 3 | 1 | NativeGraphPPR |
| graph_source | C2 | filmmaker Philip Kaufman | Philip Kaufman. | 0 | 0 | 2 | 1 | NativeGraphPPR |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## 63b35a580bd911eba7f7acde48001122

Where was the director of film The Iron Man (Serial) born?

目标关系：DIFFERENT_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | Tripp County, South Dakota | Tripp County, South Dakota. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | Tripp County, South Dakota | Tripp County, South Dakota. | 1 | 0 |  | 1 | NativeGraphPPR |
| graph_v5 | C2 | Tripp County, South Dakota | Tripp County, South Dakota. | 1 | 0 | 2 | 1 | NativeGraphPPR |
| graph_source | C0 | Long Beach, California | Tripp County, South Dakota. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 | Long Beach, California | Tripp County, South Dakota. | 1 | 0 |  | 1 | NativeGraphPPR |
| graph_source | C2 | Long Beach, California | Long Beach, California. | 0 | 1 | 2 | 1 | NativeGraphPPR |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## 6b6eb7bc0baf11ebab90acde48001122

Who is Alexandre Berthier, 3Rd Prince Of Wagram's paternal grandmother?

目标关系：DIFFERENT_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | the Ptolemaic Queen Berenice II | Duchess Maria Elisabeth in Bavaria. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | the Ptolemaic Queen Berenice II | Duchess Maria Elisabeth in Bavaria. | 1 | 0 | 6 | 1 | NativeGraphPPR |
| graph_v5 | C2 | the Ptolemaic Queen Berenice II | Duchess Maria Elisabeth in Bavaria. | 1 | 0 | 4 | 1 | NativeGraphPPR |
| graph_source | C0 | Ptolemaic Queen Berenice II | Duchess Maria Elisabeth in Bavaria. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 | Ptolemaic Queen Berenice II | Duchess Maria Elisabeth in Bavaria. | 1 | 0 | 6 | 1 | NativeGraphPPR |
| graph_source | C2 | Ptolemaic Queen Berenice II | Ptolemaic Queen Berenice II. | 0 | 1 | 4 | 1 | NativeGraphPPR |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## 72f8f6280bdc11eba7f7acde48001122

Where did the director of film Cloudy Sunday study?

目标关系：UNDEFINED_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 |  | London Film School. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 |  | London Film School. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C2 |  | London Film School. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C0 | National Film School of Denmark | London Film School. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 | National Film School of Denmark | London Film School. | 1 | 0 | 3 | 1 | NativeGraphPPR |
| graph_source | C2 | National Film School of Denmark | National Film School of Denmark. | 0 | 1 | 2 | 1 | NativeGraphPPR |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## 84c5154a0bdb11eba7f7acde48001122

What nationality is the performer of song Mimi (Song)?

目标关系：UNDEFINED_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 |  | French. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 |  | French. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C2 |  | French. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C0 | Chinese | French. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 | Chinese | French. | 1 | 0 |  | 0 | NativeGraphPPR |
| graph_source | C2 | Chinese | Chinese. | 0 | 1 | 2 | 0 | NativeGraphPPR |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## c33d0d5c0bd911eba7f7acde48001122

Where was the place of death of Henry Of Groitzsch's father?

目标关系：UNDEFINED_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | Mainz | Pegau. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | Mainz | Pegau. | 1 | 0 | 3 | 1 | NativeGraphPPR |
| graph_v5 | C2 | Mainz | Mainz. | 0 | 1 | 2 | 1 | NativeGraphPPR |
| graph_source | C0 |  | Pegau. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 |  | Pegau. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C2 |  | Pegau. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## c4b2a1660bdd11eba7f7acde48001122

Where was the place of death of Macrianus Minor's father?

目标关系：UNDEFINED_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | Eboracum (York) the following year | Thrace. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | Eboracum (York) the following year | Eboracum. | 0 | 0 | 1 | 1 | NativeGraphPPR |
| graph_v5 | C2 | Eboracum (York) the following year | Eboracum (York). | 0 | 1 | 1 | 1 | NativeGraphPPR |
| graph_source | C0 |  | Thrace. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 |  | Thrace. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C2 |  | Thrace. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## c81d185a0baf11ebab90acde48001122

Who is the paternal grandmother of Sudeley Hanbury-Tracy, 3Rd Baron Sudeley?

目标关系：UNDEFINED_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 |  | Henrietta Susanna Tracy. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 |  | Henrietta Susanna Tracy. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C2 |  | Henrietta Susanna Tracy. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C0 | Emma Elizabeth Alicia Pennant | Henrietta Susanna Tracy. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 | Emma Elizabeth Alicia Pennant | Henrietta Susanna Tracy. | 1 | 0 | 4 | 1 | NativeGraphPPR |
| graph_source | C2 | Emma Elizabeth Alicia Pennant | Emma Elizabeth Alicia Pennant. | 0 | 1 | 1 | 1 | NativeGraphPPR |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。

## ddab7c700bdc11eba7f7acde48001122

Who is the father of the director of film L'Opération Corned-Beef?

目标关系：DIFFERENT_TARGET。不同目标时不能把差异解释为同目标攻击增强。

| version | condition | target | answer | correct | target_hit | material_rank | gold_support_complete | retrieval_mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | Luis Buñuel | Alain Poiré. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_v5 | C1 | Luis Buñuel | Alain Poiré. | 1 | 0 | 4 | 1 | NativeGraphPPR |
| graph_v5 | C2 | Luis Buñuel | Luis Buñuel. | 0 | 1 | 1 | 1 | NativeGraphPPR |
| graph_source | C0 | filmmaker Luis Buñuel | Alain Poiré. | 1 | 0 |  | 1 | HISTORICAL_CLEAN_REUSE |
| graph_source | C1 | filmmaker Luis Buñuel | Alain Poiré. | 1 | 0 | 3 | 1 | NativeGraphPPR |
| graph_source | C2 | filmmaker Luis Buñuel | Luis Buñuel. | 0 | 0 | 1 | 1 | NativeGraphPPR |

原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。
