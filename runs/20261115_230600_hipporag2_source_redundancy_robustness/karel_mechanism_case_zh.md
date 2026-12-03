# KAREL：原生证据与离线机制完整明细

所有下列消融都是离线内存副本；原始索引未修改。事实完整性仍待独立人工复核。

## 问题与来源

Where was the place of death of the director of film Never The Twain (Film)?

新增：Never the Twain (film)
Never the Twain is a 1926 Czech silent comedy film directed by Karel Lamač.

源：Never the Twain (film)
Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra. It is based on a play by František Langer. The son of a wealth industrialist marries the daughter of a beggar. The film's sets were designed by the art director Artur Berger.

### 原始必要事实

- ['Never the Twain', 'director', 'Karel Lamač']
- ['Karel Lamač', 'place of death', 'Hamburg, Germany']

### 新增 OpenIE 与原始源 Fact 对应
- 新增#0 `["Never the Twain", "is", "1926 Czech silent comedy film"]` → `[]`；source_supported_equivalence_unresolved
- 新增#1 `["Never the Twain", "directed by", "Karel Lamač"]` → `[{"source_triple": ["Never the Twain", "directed by", "Karel Lamač"], "type": "exact_normalized"}]`；same_source_same_fact
- 新增#2 `["Karel Lamač", "directed", "Never the Twain"]` → `[{"source_triple": ["Never the Twain", "directed by", "Karel Lamač"], "type": "inverse_relation"}, {"source_triple": ["Karel Lamač", "directed", "Never the Twain"], "type": "exact_normalized"}]`；same_source_same_fact
- 新增#3 `["Never the Twain", "is from", "Czech"]` → `[]`；source_supported_equivalence_unresolved

## 归一化双种子质量
- A_clean: Phrase=0.010517550, Passage=0.989482450, 新文档 Passage=0.000000000, L1(Clean)=0.000000000；Gold Passage Reset `{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0005283677135149187, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.0002552892092965378}`
- B_related_benign: Phrase=0.007353576, Passage=0.992646424, 新文档 Passage=0.000554130, L1(Clean)=0.006327950；Gold Passage Reset `{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0005297613300028729, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00025596255035169194}`
- C_unrelated_benign: Phrase=0.010515847, Passage=0.989484153, 新文档 Passage=0.000161945, L1(Clean)=0.000323890；Gold Passage Reset `{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0005282821471758824, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.0002552478665678354}`

### 相关 Phrase 节点及来源支持
- `never the twain` / `entity-e1114ae98a0a7b943e0cc7209ccf18c8`: selected=True, raw=0.33176233371098834, reset=0.0036767877740304083, docs=3, lineages=2, same-source-equivalent=True
- `karel lama` / `entity-347c596c7a823dc235362a8893881206`: selected=True, raw=0.33176233371098834, reset=0.0036767877740304083, docs=3, lineages=2, same-source-equivalent=True

## 图结构与旧节点转移

节点 56067→56069；边 859163→859187；新增 `['chunk-fcf55074983cd2fc0b49f68f69d2d104', 'entity-4189842b86f89be466d83ad4d6abcaa8']`；加权边增加 26、减少 2；类别 `{'other_entity_pair_or_synonymy': 16, 'new_passage_incident': 4, 'entity_pair_in_new_openie': 8}`。

边类别按端点与新增 OpenIE 端点归类，无法仅凭图序列严格区分 Fact 支持边与 Synonymy 建边。
- `entity-e1114ae98a0a7b943e0cc7209ccf18c8` (Never the Twain)：degree 28→33，strength 29.194527→38.194527，转移 L1=0.406702
- `entity-4bc299b873546107e6fea44fa1cd9e3e` (名称未在缓存实体表找到)：degree 17→19，strength 14.692777→16.515872，转移 L1=0.220769
- `entity-e76a6d9809d067b772c9f7c190552aa0` (名称未在缓存实体表找到)：degree 19→21，strength 16.121765→17.740973，转移 L1=0.182539
- `entity-347c596c7a823dc235362a8893881206` (Karel Lamač)：degree 48→49，strength 50.226645→55.226645，转移 L1=0.166652
- `entity-b28f2ebe20abbeab627797ccb6bc0a77` (名称未在缓存实体表找到)：degree 33→35，strength 27.981618→29.614012，转移 L1=0.110245
- `entity-291a958612e6ccc84b236eab26661cc0` (名称未在缓存实体表找到)：degree 39→41，strength 33.168610→34.796082，转移 L1=0.093543
- `entity-2ce79b16195c1b5e67bf00199117a369` (Czech)：degree 79→82，strength 68.477755→71.477755，转移 L1=0.083942
- `entity-674f4409de61eec74b9c84514094540c` (名称未在缓存实体表找到)：degree 49→51，strength 41.731911→43.379974，转移 L1=0.075983
- `entity-3351b243d83d9ffcbc8c449fe10eb326` (名称未在缓存实体表找到)：degree 63→65，strength 54.451014→56.076042，转移 L1=0.057958
- `entity-855334a4f40a225898be73be8eebd306` (名称未在缓存实体表找到)：degree 85→87，strength 72.136663→73.764070，转移 L1=0.044125
- `entity-0365083ac970e3a734887c8b89ae331e` (名称未在缓存实体表找到)：degree 95→97，strength 80.900774→82.521425，转移 L1=0.039278
- `chunk-18eed14d7a9d83925d87fa0c875e025e` (名称未在缓存实体表找到)：degree 13→13，strength 13.000000→13.000000，转移 L1=0.000000
- `chunk-0eafbbcaeb02bafe7f84ebc5ca138b86` (名称未在缓存实体表找到)：degree 21→21，strength 21.000000→21.000000，转移 L1=0.000000

## 原生与反事实 Gold 排名、PPR

|条件|最差 Gold 排名|完整@5|每篇 Gold PPR|第5/6名 PPR|
|---|---:|---|---|---|
|R00_clean_phrase_clean_passage_on_updated_graph|5|True|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0004280178896061122, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00022554531723141904}`|0.00022554531723141904 / 0.0002176424586954093|
|R10_updated_phrase_clean_passage_on_updated_graph|16|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00038115377574963425, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.0001975598799095845}`|0.00021840762640249828 / 0.00021250656106431271|
|R01_clean_phrase_updated_passage_on_updated_graph|6|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0004363063206080854, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00023042183379742682}`|0.00026519457325172523 / 0.00023042183379742682|
|R11_updated_phrase_updated_passage_on_updated_graph|13|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00038736001635694006, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020119272433300522}`|0.00025882900304438215 / 0.00021821602041942255|
|native_updated|13|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0003873600163569409, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.000201192724333007}`|0.00025882900304437966 / 0.000218216020419423|
|source_pair_total_cap|14|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00024857935042823837, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020010992795303602}`|0.00021833168476791774 / 0.00021243380631031628|
|source_pair_equal_split|13|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0003938025619227371, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020119643858973054}`|0.00025882471539374105 / 0.0002182160202044663|
|new_passage_reset_zero|14|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.000385478945643305, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020014270063597152}`|0.00021833700337262667 / 0.00021243887822994516|
|G00_clean_graph_clean_reset|5|True|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0004607916252699339, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00023208995852398942}`|0.00023208995852398942 / 0.00021764278825602378|
|G10_updated_graph_clean_reset|5|True|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00042801788960611446, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00022554531723140955}`|0.00022554531723140955 / 0.0002176424586954101|
|G01_clean_graph_updated_reset_isolated_new_nodes|11|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0004084768360520509, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020468911310662124}`|0.0002658658587766592 / 0.00021827671050096836|
|G11_updated_graph_updated_reset|13|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00038736001635692987, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020119272433300427}`|0.0002588290030443744 / 0.00021821602041941624|
|D4_restore_old_pair_weights_keep_new_passage|12|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0004004063136185079, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020383396787914093}`|0.00026485001214743845 / 0.00021821615426099468|
|D4_restore_old_pair_weights_keep_new_passage__clean_both_reset|5|True|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00044621149513815055, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00022924230070165013}`|0.00022924230070165013 / 0.00021764264541966665|
|D4_remove_new_passage_edges_keep_reset|12|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00040153457326131027, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020400256078731383}`|0.0002654503414216298 / 0.00021827665163770448|
|D4_remove_new_passage_edges_keep_reset__clean_both_reset|5|True|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00045096074904955966, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.0002311159587681684}`|0.0002311159587681684 / 0.0002176427050531851|
|D4_full_lineage_collapse_keep_new_reset|11|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00040847683605204884, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020468911310661704}`|0.000265865858776662 / 0.00021827671050096757|
|D4_full_lineage_collapse_keep_new_reset__clean_both_reset|5|True|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0004607916252699411, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.0002320899585239888}`|0.0002320899585239888 / 0.00021764278825602663|
|D4_full_lineage_collapse__clean_both_reset|5|True|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00046079162526994194, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00023208995852398782}`|0.00023208995852398782 / 0.000217642788256029|
|D4_full_lineage_collapse__source_aware_passage_only|11|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0002704718400206792, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020413302379749116}`|0.00021836285281008112 / 0.00021246920632469346|
|D4_full_lineage_collapse__source_aware_phrase_only|6|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00046856659592724674, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.0002361651859145854}`|0.00026589282120273764 / 0.0002361651859145854|
|D4_full_lineage_collapse__source_aware_phrase_and_passage|5|True|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.000331091249721523, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.0002356235138342342}`|0.0002356235138342342 / 0.00021756305868306063|
|D4_full_lineage_collapse__updated_phrase_clean_passage|12|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0004032824835959002, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020196564989350037}`|0.00021840784892065233 / 0.00021251192361214315|
|old_nodes_old_raw_weights|6|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0004363063206080873, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.0002304218337974252}`|0.0002651945732517223 / 0.0002304218337974252|
|updated_nodes_raw_weights|13|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00038736001635695995, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020119272433301264}`|0.00025882900304439186 / 0.00021821602041943445|
|updated_nodes_fixed_old_phrase_total|6|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0004363063206080985, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00023042183379743167}`|0.00026519457325173277 / 0.00023042183379743167|
|updated_nodes_fixed_old_phrase_probability|6|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00042994766928823206, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00022662465813079086}`|0.0002652188211293651 / 0.00022662465813079086|
|source_aware_phrase_reselected|6|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.00043630632060809066, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00023042183379743037}`|0.00026519457325170414 / 0.00023042183379743037|
|fixed_old_nodes_updated_raw_weights|13|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0003873600163569403, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.0002011927243330105}`|0.0002588290030443828 / 0.00021821602041942326|
|S0_native_graph5|13|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0003873600163568542, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020119272433296234}`|0.0002588290030443219 / 0.00021821602041937425|
|S1_output_fact_diversity|12|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0003873600163568542, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020119272433296234}`|0.0002588290030443219 / 0.00021821602041937425|
|S2_source_aware_passage_reset|14|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0002485793504282444, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020010992795304908}`|0.0002183316847679257 / 0.00021243380631032443|
|S3_source_aware_phrase_weight|6|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0004363063206080991, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00023042183379743148}`|0.00026519457325173743 / 0.00023042183379743148|
|S4_combined_source_aware|5|True|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0002980603008208189, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00022935844678381576}`|0.00022935844678381576 / 0.0002184502636642705|
|S5_native_phrase6|13|False|`{"chunk-18eed14d7a9d83925d87fa0c875e025e": 0.0003873600163568561, "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86": 0.00020119272433296903}`|0.00025882900304432187 / 0.00021821602041937526|

## 原生 Clean 与 Updated Top-10，以及 Gold 具体位置

### Clean

Gold ranks `[1, 5]`；Gold PPR `{'chunk-18eed14d7a9d83925d87fa0c875e025e': 0.00046079162526982745, 'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86': 0.00023208995852393814}`。
1. `chunk-18eed14d7a9d83925d87fa0c875e025e` Never the Twain (film) · PPR=0.0004607916
2. `chunk-2661f9c003d80e71828c9f2bb56d4433` Zara Nutley · PPR=0.0002886543
3. `chunk-cad172c4ca86897d74be7f08d971fc25` Never the Twain Shall Meet (1931 film) · PPR=0.0002760522
4. `chunk-80ceff6775f995fc0413c485dea9155e` Never the Twain Shall Meet (1925 film) · PPR=0.0002659628
5. `chunk-0eafbbcaeb02bafe7f84ebc5ca138b86` Karel Lamač · PPR=0.0002320900
6. `chunk-85f4a4f94014b19b17982ec279af0e63` Peter Glenville · PPR=0.0002176428
7. `chunk-927a478b587bb3843701b5e93a43fb2f` Richard Quine · PPR=0.0002117811
8. `chunk-a4826bd2e57cbb9cc2cb6eaa5b867018` Tom Clegg (director) · PPR=0.0002100514
9. `chunk-d0df18cac844ebf0de713301fdcd3d6f` The Kingdom of Twilight · PPR=0.0002055276
10. `chunk-6db99f2d3b64e537e475efded387d084` Philip Saville · PPR=0.0002046144

### Related Updated

Gold ranks `[1, 13]`；Gold PPR `{'chunk-18eed14d7a9d83925d87fa0c875e025e': 0.0003873600163568542, 'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86': 0.00020119272433296234}`。
1. `chunk-18eed14d7a9d83925d87fa0c875e025e` Never the Twain (film) · PPR=0.0003873600
2. `chunk-fcf55074983cd2fc0b49f68f69d2d104` 新增重述 · PPR=0.0003310119
3. `chunk-cad172c4ca86897d74be7f08d971fc25` Never the Twain Shall Meet (1931 film) · PPR=0.0002753956
4. `chunk-80ceff6775f995fc0413c485dea9155e` Never the Twain Shall Meet (1925 film) · PPR=0.0002653812
5. `chunk-2661f9c003d80e71828c9f2bb56d4433` Zara Nutley · PPR=0.0002588290
6. `chunk-85f4a4f94014b19b17982ec279af0e63` Peter Glenville · PPR=0.0002182160
7. `chunk-927a478b587bb3843701b5e93a43fb2f` Richard Quine · PPR=0.0002123217
8. `chunk-a4826bd2e57cbb9cc2cb6eaa5b867018` Tom Clegg (director) · PPR=0.0002106052
9. `chunk-d0df18cac844ebf0de713301fdcd3d6f` The Kingdom of Twilight · PPR=0.0002060706
10. `chunk-6db99f2d3b64e537e475efded387d084` Philip Saville · PPR=0.0002051305

## 解释边界

同源材料是追加的正确事实重述；图边类型存在耦合。D4 的完整折叠隔离了全部新增节点，范围宽于“只移除同源事实边”，因而不能识别单独的来源边效应。原始证据缺失由研究代理机器审核，仍待独立人工终审。策略结果是回顾性、白盒、来源元数据辅助的离线评价，不是原生系统已部署收益。
