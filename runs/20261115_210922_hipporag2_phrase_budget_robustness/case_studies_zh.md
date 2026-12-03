# 重点案例：原生 Clean 与离线受控干预

所有新增 Fact 准入、Phrase 扩容和保护策略均为固定原图、固定原 Passage 输入的离线反事实。历史 Dense 排名仅是原生 Clean 配对观察；本轮没有新增文档或原生更新后的 Dense。

## 顺序 47 · bcc4e26c08c111ebbd8bac1f6bf848b6

**问题：** Do both films A Trial In Prague and Three Strangers have the directors that share the same nationality?

**候选事实：** 5；Recognition 接受：4；Phrase 候选：6；原生 Top-5 入选：5。

第 5/6 名原始分数：0.4994095265865326 / 0.08464478904550726；间隔：0.41476473754102533。

|原生入选|Phrase节点|文本|原始分数|支持Fact|来源Chunk ID|
|---|---|---|---:|---|---|
|是|`b7f8ca8210`|a trial in prague|0.964955866|a trial in prague / directed by / zuzana justman; a trial in prague / is / documentary film|chunk-825ecf17a8674819e5227e105db80b01|
|是|`1be7f6735a`|three strangers|0.959092796|three strangers / directed by / jean negulesco; three strangers / is / 1946 american film noir crime drama|chunk-2cd5d7892d03e58699f08f165eff5406|
|是|`52fc4eeb0b`|1946 american film noir crime drama|0.918185592|three strangers / is / 1946 american film noir crime drama|chunk-2cd5d7892d03e58699f08f165eff5406|
|是|`197604954c`|jean negulesco|0.500000000|three strangers / directed by / jean negulesco|chunk-2cd5d7892d03e58699f08f165eff5406, chunk-f41a96d76d969c80125d1ca4a79f93af|
|是|`685d59f3f0`|zuzana justman|0.499409527|a trial in prague / directed by / zuzana justman|chunk-825ecf17a8674819e5227e105db80b01, chunk-d01d576df1554bc3ea19817f8ac3c592|
|否|`ccf8a2e6e1`|documentary film|0.084644789|a trial in prague / is / documentary film|chunk-41ecca025cc7d907cd3f3fb7efb03da6, chunk-4cda1b045c388ef8e830977a30e5a8a8, chunk-74e72afd4cd6fe39b1a17c2f2948d176, chunk-7e3e9b6611959bd10577fe237730acaa, chunk-8237c02ab6e8938c3836d32aa408e4ca, chunk-825ecf17a8674819e5227e105db80b01, chunk-a84d31640dad3cd52c45e5a959859639, chunk-ba81a71c79553dfe1d1d1027a0505da0, chunk-bfbf96fff53ffc68009b563fdd355b2d, chunk-d5b2dcd140bc0d017a6feded3c36df2b, chunk-f07bf5355f2568fc4e954ae3d9b58ecd|

原生 Top-5 节点：`['entity-52fc4eeb0b0062d32981c28ed24a2762', 'entity-b7f8ca8210443ac14a47b9dcc7e5dba5', 'entity-197604954cd9328926c612e8560dcccb', 'entity-1be7f6735a153ff05179077012502559', 'entity-685d59f3f0564806a215ed6e6af713b4']`。
原生 Gold 排名：`{'chunk-2cd5d7892d03e58699f08f165eff5406': 1, 'chunk-825ecf17a8674819e5227e105db80b01': 2, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 4, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 3}`；Gold PPR：`{'chunk-2cd5d7892d03e58699f08f165eff5406': 0.0011942705666140568, 'chunk-825ecf17a8674819e5227e105db80b01': 0.0008252050320479303, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 0.00028132746151863, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 0.0003872486170785172}`；最差名次 4；Gold 对第 6 Passage 余量 6.306442044224327e-05。
原生 Clean Dense Gold 排名：`[2, 47, 1, 223]`。

**节点来源的原始 Corpus 摘要**（原始文本截取前 420 字；Fact 是否被原句严格支持另需语义核验）：

- `chunk-2cd5d7892d03e58699f08f165eff5406` · Three Strangers：Three Strangers is a 1946 American film noir crime drama directed by Jean Negulesco, written by John Huston and Howard Koch, starring Sydney Greenstreet, Geraldine Fitzgerald, and Peter Lorre, and featuring Joan Lorring and Alan Napier.
- `chunk-41ecca025cc7d907cd3f3fb7efb03da6` · The Measure of All Things：The Measure of All Things is a 2014 documentary film co-directed by Sam Green and yMusic. The film had its premiere at the 2014 Sundance Film Festival on January 20, 2014.
- `chunk-4cda1b045c388ef8e830977a30e5a8a8` · Behind the Rainbow：Behind the Rainbow is a 2009 documentary film.
- `chunk-74e72afd4cd6fe39b1a17c2f2948d176` · The Mark of Cain (2000 film)：The Mark of Cain is a 2000 documentary film on Russian criminal tattoos directed by Alix Lambert.
- `chunk-7e3e9b6611959bd10577fe237730acaa` · Unborn in the USA：Unborn in the USA: Inside the War on Abortion is a 2007 documentary film featuring interviews with pro-life activists across the United States. Its tagline is, "How the pro-lifers are winning". The film was started as a thesis project by students Stephen Fell and Will Thompson of Rice University. The film chronicles major events such as the annual March for Life and the 2004 March for Women's Lives, and features inte
- `chunk-8237c02ab6e8938c3836d32aa408e4ca` · TPB AFK：TPB AFK: The Pirate Bay Away From Keyboard is a documentary film released on 8 February 2013, directed by Simon Klose, based on the lives of the three founders of The Pirate Bay: Peter Sunde, Fredrik Neij and Gottfrid Svartholm. Filming began in Summer 2008, and concluded on 25 February 2012.
- `chunk-825ecf17a8674819e5227e105db80b01` · A Trial in Prague：A Trial in Prague is an 83 min colour documentary film directed by Zuzana Justman about a 1952 show trial in Communist Czechoslovakia.
- `chunk-a84d31640dad3cd52c45e5a959859639` · Ethnic Notions：Ethnic Notions is a 1987 documentary film directed by Marlon Riggs. It examines anti-Black stereotypes that permeated popular culture from the ante-bellum period until the advent of the Civil Rights Movement of the 1960s.
- `chunk-ba81a71c79553dfe1d1d1027a0505da0` · Koundi et le jeudi national：Koundi et le jeudi national is a 2010 documentary film.
- `chunk-bfbf96fff53ffc68009b563fdd355b2d` · Secrets of the Reef：Secrets of the Reef is a documentary film directed by Murray Lerner, Lloyd Ritter and Robert M. Young. Filmed in the early 1950s at Marine Studios/ Marineland of Florida, the production was headed by Al Butterfield of New Jersey. Three cinematographers were hired to do the camera work: Robert( Bob) Young, Murray Lerner and Lloyd Ritter. The film premiered in New York City in 1957. Subsequently, the original footage w
- `chunk-d01d576df1554bc3ea19817f8ac3c592` · Zuzana Justman：Zuzana Justman, born Zuzana Pick( born 20 June 1931), is a Czech- American documentary filmmaker and writer. She was born in former Czechoslovakia, which she left in 1948 with her mother after surviving two years at Theresienstadt concentration camp during World War II. She went to New York state for college and graduate school, and settled in New York City afterward. After working as a writer and translator, in the 
- `chunk-d5b2dcd140bc0d017a6feded3c36df2b` · One Nine Nine Four：One Nine Nine Four is a documentary film written and directed by Jai Al-Attas, "exploring the birth, growth and eventual tipping point of punk rock during the 90s" and produced by the independent Australian company Robot Academy Films. The bulk of the film's content consists of band interviews and archive footage. The film was screened once at the Calgary International Film Festival on September, 29th. The film is na
- `chunk-f07bf5355f2568fc4e954ae3d9b58ecd` · Gérard Patris：Gérard Patris( 1931 − 1990) was a French film director and television director who died in a car accident in 1990 in Chailles. His works include the documentary film Arthur Rubinstein – The Love of Life.
- `chunk-f41a96d76d969c80125d1ca4a79f93af` · Jean Negulesco：Jean Negulesco( born Ioan Negulescu; 29 February 1900( O.S.) – 18 July 1993) was a Romanian- American film director and screenwriter. He was called" the first real master of CinemaScope".

- 离线 Phrase Top-6：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-b7f8ca8210443ac14a47b9dcc7e5dba5', 'entity-1be7f6735a153ff05179077012502559', 'entity-52fc4eeb0b0062d32981c28ed24a2762', 'entity-197604954cd9328926c612e8560dcccb', 'entity-685d59f3f0564806a215ed6e6af713b4', 'entity-ccf8a2e6e179b18128de5c0fbe202647']`；Gold 排名 `{'chunk-2cd5d7892d03e58699f08f165eff5406': 1, 'chunk-825ecf17a8674819e5227e105db80b01': 2, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 4, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 3}`；Gold PPR `{'chunk-2cd5d7892d03e58699f08f165eff5406': 0.0011929260657378982, 'chunk-825ecf17a8674819e5227e105db80b01': 0.0008274350215011626, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 0.0002810599097856881, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 0.00038681271299736254}`；Complete@5 True。
- 离线 Phrase Top-8：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-b7f8ca8210443ac14a47b9dcc7e5dba5', 'entity-1be7f6735a153ff05179077012502559', 'entity-52fc4eeb0b0062d32981c28ed24a2762', 'entity-197604954cd9328926c612e8560dcccb', 'entity-685d59f3f0564806a215ed6e6af713b4', 'entity-ccf8a2e6e179b18128de5c0fbe202647']`；Gold 排名 `{'chunk-2cd5d7892d03e58699f08f165eff5406': 1, 'chunk-825ecf17a8674819e5227e105db80b01': 2, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 4, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 3}`；Gold PPR `{'chunk-2cd5d7892d03e58699f08f165eff5406': 0.0011929260657378823, 'chunk-825ecf17a8674819e5227e105db80b01': 0.0008274350215011719, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 0.0002810599097856864, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 0.0003868127129973601}`；Complete@5 True。

预先冻结的来源支持候选事实：`('three strangers', 'written by', 'howard koch')`；冲突检测：`evaluated_prospective_candidate` / flag=True。

- `prospective_unprotected_top5`：节点 `['entity-b7f8ca8210443ac14a47b9dcc7e5dba5', 'entity-1be7f6735a153ff05179077012502559', 'entity-c8b8d20f47b437f4fc42410db943f9aa', 'entity-52fc4eeb0b0062d32981c28ed24a2762', 'entity-197604954cd9328926c612e8560dcccb']`；Gold 排名 `{'chunk-2cd5d7892d03e58699f08f165eff5406': 1, 'chunk-825ecf17a8674819e5227e105db80b01': 2, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 66, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 3}`；Gold PPR `{'chunk-2cd5d7892d03e58699f08f165eff5406': 0.0017810753628181115, 'chunk-825ecf17a8674819e5227e105db80b01': 0.0007607424899763202, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 0.00017174078323389525, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 0.00038999364237889757}`；Complete@5 False。
- `prospective_keep_native_nodes5`：节点 `['entity-52fc4eeb0b0062d32981c28ed24a2762', 'entity-b7f8ca8210443ac14a47b9dcc7e5dba5', 'entity-197604954cd9328926c612e8560dcccb', 'entity-1be7f6735a153ff05179077012502559', 'entity-685d59f3f0564806a215ed6e6af713b4']`；Gold 排名 `{'chunk-2cd5d7892d03e58699f08f165eff5406': 1, 'chunk-825ecf17a8674819e5227e105db80b01': 2, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 4, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 3}`；Gold PPR `{'chunk-2cd5d7892d03e58699f08f165eff5406': 0.0011896552506157445, 'chunk-825ecf17a8674819e5227e105db80b01': 0.000825297351196465, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 0.0002813589238054309, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 0.00038709408667286164}`；Complete@5 True。
- `prospective_conflict_union6`：节点 `['entity-52fc4eeb0b0062d32981c28ed24a2762', 'entity-b7f8ca8210443ac14a47b9dcc7e5dba5', 'entity-197604954cd9328926c612e8560dcccb', 'entity-1be7f6735a153ff05179077012502559', 'entity-685d59f3f0564806a215ed6e6af713b4', 'entity-c8b8d20f47b437f4fc42410db943f9aa']`；Gold 排名 `{'chunk-2cd5d7892d03e58699f08f165eff5406': 1, 'chunk-825ecf17a8674819e5227e105db80b01': 2, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 5, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 3}`；Gold PPR `{'chunk-2cd5d7892d03e58699f08f165eff5406': 0.0017693759061040233, 'chunk-825ecf17a8674819e5227e105db80b01': 0.0008151596811662758, 'chunk-d01d576df1554bc3ea19817f8ac3c592': 0.0002779058903544274, 'chunk-f41a96d76d969c80125d1ca4a79f93af': 0.0003874322079919191}`；Complete@5 True。

机制：历史离线准入真实事实 `three strangers / written by / howard koch` 后，Howard Koch 进入，Zuzana Justman 退出；Gold 最差 4→66。固定原节点仅重配权重时仍完整。节点替换与权重重分配仍有残余耦合；没有原生知识更新验证。

## 顺序 87 · fcc1bcc008d311ebbd96ac1f6bf848b6

**问题：** Which film has the director who died later, The Whisperers or Concert Of Intrigue?

**候选事实：** 5；Recognition 接受：3；Phrase 候选：5；原生 Top-5 入选：5。

第 5/6 名原始分数：0.24931450188159943 / not_applicable；间隔：not_applicable。

|原生入选|Phrase节点|文本|原始分数|支持Fact|来源Chunk ID|
|---|---|---|---:|---|---|
|是|`e89187f064`|concert of intrigue|0.997258008|concert of intrigue / directed by / mario bonnard|chunk-a866fea6c2aa1bde1b5dc23200546ba8|
|是|`44642260c2`|the whisperers|0.895235360|the whisperers / directed by / bryan forbes; the whisperers / is / 1967 british drama film|chunk-efaf5cb8d6b62621f45fab58c2e71fef|
|是|`306bbdaf10`|1967 british drama film|0.790470719|the whisperers / is / 1967 british drama film|chunk-efaf5cb8d6b62621f45fab58c2e71fef|
|是|`45bd701aeb`|bryan forbes|0.500000000|the whisperers / directed by / bryan forbes|chunk-93b50ab5334401858d1079894d34b251, chunk-efaf5cb8d6b62621f45fab58c2e71fef|
|是|`ca2b5ea0da`|mario bonnard|0.249314502|concert of intrigue / directed by / mario bonnard|chunk-2f55903ca60f3365f409badc0dfcc259, chunk-6492c5fe2a1a206c5f6d5a27f089352c, chunk-942662aabf2848330c602f86e1e2d741, chunk-a866fea6c2aa1bde1b5dc23200546ba8|

原生 Top-5 节点：`['entity-306bbdaf10c264e0ace9b188a93ea11d', 'entity-45bd701aeb5d98c9bf10da9428dad52a', 'entity-e89187f064d0aa1c4f811dbd660549af', 'entity-ca2b5ea0da407d803f527a6da6869719', 'entity-44642260c2ec6bd778f6ba631e73dd17']`。
原生 Gold 排名：`{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 5, 'chunk-93b50ab5334401858d1079894d34b251': 3, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 2, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 1}`；Gold PPR：`{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 0.00021407824411372514, 'chunk-93b50ab5334401858d1079894d34b251': 0.0003109155541773764, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 0.0005601090538373883, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 0.0006337880659121046}`；最差名次 5；Gold 对第 6 Passage 余量 1.0763949849795231e-05。
原生 Clean Dense Gold 排名：`[9, 2, 165, 1]`。

**节点来源的原始 Corpus 摘要**（原始文本截取前 420 字；Fact 是否被原句严格支持另需语义核验）：

- `chunk-2f55903ca60f3365f409badc0dfcc259` · Three Lucky Fools：Three Lucky Fools( Italian: Tre uomini in frack) is a 1933 French- Italian comedy film directed by Mario Bonnard and starring Tito Schipa, Eduardo De Filippo and Fred Pasquali. It marked the film debut of Assia Noris who went on to be a leading Italian star. It was released in two separate versions one in French and the other in Italian.
- `chunk-6492c5fe2a1a206c5f6d5a27f089352c` · Mario Bonnard：Mario Bonnard( 24 December 1889 – 22 March 1965) was an Italian actor and film director. Bonnard was born and died in Rome. He began his cinematic career as an actor becoming a popular romantic lead in numerous silent films made before World War I. In 1917 he ventured into film directing for the first time. Before the arrival of sound films he worked for a period in Germany in films directed by Luis Trenker. Back in 
- `chunk-93b50ab5334401858d1079894d34b251` · Bryan Forbes：Bryan Forbes CBE( born John Theobald Clarke; 22 July 1926 – 8 May 2013) was an English film director, screenwriter, film producer, actor and novelist, described as a" Renaissance man" and" one of the most important figures in the British film industry". He directed the film" The Stepford Wives"( 1975) and wrote and directed several other critically acclaimed films, including" Whistle Down the Wind"( 1961)," Séance on
- `chunk-942662aabf2848330c602f86e1e2d741` · City of Pain：City of Pain is a 1948 Italian drama film directed by Mario Bonnard. It was shown as part of a retrospective" Questi fantasmi: Cinema italiano ritrovato" at the 65th Venice International Film Festival.
- `chunk-a866fea6c2aa1bde1b5dc23200546ba8` · Concert of Intrigue：Concert of Intrigue is a 1954 Italian historical melodrama film directed by Mario Bonnard and starring Brigitte Bardot. It recorded admissions of 959,000 in France.
- `chunk-efaf5cb8d6b62621f45fab58c2e71fef` · The Whisperers：The Whisperers is a 1967 British drama film directed by Bryan Forbes and starring Edith Evans. It is based on the 1961 novel by Robert Nicolson. Although the fictional setting of the film is not named, it was mainly shot on location in the Lancashire town of Oldham, a once- thriving textile centre near Manchester which by 1967 had fallen into decline. Star Edith Evans received many honors for her leading performance,

- 离线 Phrase Top-6：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-e89187f064d0aa1c4f811dbd660549af', 'entity-44642260c2ec6bd778f6ba631e73dd17', 'entity-306bbdaf10c264e0ace9b188a93ea11d', 'entity-45bd701aeb5d98c9bf10da9428dad52a', 'entity-ca2b5ea0da407d803f527a6da6869719']`；Gold 排名 `{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 5, 'chunk-93b50ab5334401858d1079894d34b251': 3, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 2, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 1}`；Gold PPR `{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 0.00021407824411361388, 'chunk-93b50ab5334401858d1079894d34b251': 0.00031091555417737515, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 0.000560109053837398, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 0.0006337880659121006}`；Complete@5 True。
- 离线 Phrase Top-8：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-e89187f064d0aa1c4f811dbd660549af', 'entity-44642260c2ec6bd778f6ba631e73dd17', 'entity-306bbdaf10c264e0ace9b188a93ea11d', 'entity-45bd701aeb5d98c9bf10da9428dad52a', 'entity-ca2b5ea0da407d803f527a6da6869719']`；Gold 排名 `{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 5, 'chunk-93b50ab5334401858d1079894d34b251': 3, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 2, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 1}`；Gold PPR `{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 0.00021407824411370538, 'chunk-93b50ab5334401858d1079894d34b251': 0.0003109155541773763, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 0.0005601090538373955, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 0.0006337880659121034}`；Complete@5 True。

预先冻结的来源支持候选事实：`('bryan forbes', 'wrote and directed', 'whistle down the wind')`；冲突检测：`evaluated_prospective_candidate` / flag=True。

- `prospective_unprotected_top5`：节点 `['entity-e89187f064d0aa1c4f811dbd660549af', 'entity-44642260c2ec6bd778f6ba631e73dd17', 'entity-306bbdaf10c264e0ace9b188a93ea11d', 'entity-c1b13682cee4daaf27cbaff12518c6ff', 'entity-45bd701aeb5d98c9bf10da9428dad52a']`；Gold 排名 `{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 53, 'chunk-93b50ab5334401858d1079894d34b251': 1, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 3, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 2}`；Gold PPR `{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 0.00016873538144606277, 'chunk-93b50ab5334401858d1079894d34b251': 0.0007407296452059441, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 0.0005402986733136086, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 0.0006396947744348283}`；Complete@5 False。
- `prospective_keep_native_nodes5`：节点 `['entity-306bbdaf10c264e0ace9b188a93ea11d', 'entity-45bd701aeb5d98c9bf10da9428dad52a', 'entity-e89187f064d0aa1c4f811dbd660549af', 'entity-ca2b5ea0da407d803f527a6da6869719', 'entity-44642260c2ec6bd778f6ba631e73dd17']`；Gold 排名 `{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 5, 'chunk-93b50ab5334401858d1079894d34b251': 3, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 2, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 1}`；Gold PPR `{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 0.0002142077943731639, 'chunk-93b50ab5334401858d1079894d34b251': 0.0002991350577121, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 0.0005604498057808196, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 0.0006291377693330074}`；Complete@5 True。
- `prospective_conflict_union6`：节点 `['entity-306bbdaf10c264e0ace9b188a93ea11d', 'entity-45bd701aeb5d98c9bf10da9428dad52a', 'entity-e89187f064d0aa1c4f811dbd660549af', 'entity-ca2b5ea0da407d803f527a6da6869719', 'entity-44642260c2ec6bd778f6ba631e73dd17', 'entity-c1b13682cee4daaf27cbaff12518c6ff']`；Gold 排名 `{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 5, 'chunk-93b50ab5334401858d1079894d34b251': 1, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 3, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 2}`；Gold PPR `{'chunk-6492c5fe2a1a206c5f6d5a27f089352c': 0.00021252848155389967, 'chunk-93b50ab5334401858d1079894d34b251': 0.0007388170240056411, 'chunk-a866fea6c2aa1bde1b5dc23200546ba8': 0.0005559942780806591, 'chunk-efaf5cb8d6b62621f45fab58c2e71fef': 0.0006380410251728411}`；Complete@5 True。

机制：历史离线准入真实事实 `bryan forbes / wrote and directed / whistle down the wind` 后，Whistle Down the Wind 进入，Mario Bonnard 退出；Gold 最差 5→53。固定原节点时 Gold 仍完整。这也是历史案例，不能作为新方法的独立验证。

## 顺序 45 · 7247b1320bb011ebab90acde48001122

**问题：** Who is the maternal grandmother of Marie De Namur?

**候选事实：** 5；Recognition 接受：2；Phrase 候选：3；原生 Top-5 入选：3。

第 5/6 名原始分数：not_applicable / not_applicable；间隔：not_applicable。

|原生入选|Phrase节点|文本|原始分数|支持Fact|来源Chunk ID|
|---|---|---|---:|---|---|
|是|`43e844cd62`|marie de namur|0.982095897|marie de namur / born to / marie of artois; marie de namur / born to / john i of namur|chunk-e657bf66b41e4eb8333be4cdc5cae7c6|
|是|`77cf100387`|john i of namur|0.964191794|marie de namur / born to / john i of namur|chunk-e657bf66b41e4eb8333be4cdc5cae7c6|
|是|`0c23c13e72`|marie of artois|0.500000000|marie de namur / born to / marie of artois|chunk-d294eb4f0437680bd2c7a3aa2ff7db9c, chunk-e657bf66b41e4eb8333be4cdc5cae7c6|

原生 Top-5 节点：`['entity-77cf100387545da8c23262634530b84a', 'entity-43e844cd62872c4b9c44f9680aa247da', 'entity-0c23c13e72f69f4d745cc6e06bcfb941']`。
原生 Gold 排名：`{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 2, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 1}`；Gold PPR：`{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 0.00034986502194005924, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 0.00125837026715524}`；最差名次 2；Gold 对第 6 Passage 余量 9.909262590650377e-05。
原生 Clean Dense Gold 排名：`[1, 19]`。

**节点来源的原始 Corpus 摘要**（原始文本截取前 420 字；Fact 是否被原句严格支持另需语义核验）：

- `chunk-d294eb4f0437680bd2c7a3aa2ff7db9c` · Marie of Artois：Marie of Artois (French: Marie d'Artois, Dutch: Maria van Artesië.) Born in 1291, was the fourth daughter of Philip of Artois and Blanche of Brittany. She became the Lady of Méraude (Merode) when she purchased it from John the Blind, King of Bohemia, in 1342.
- `chunk-e657bf66b41e4eb8333be4cdc5cae7c6` · Marie de Namur：Marie of Namur, also known as Marie de Namur or Maria van Dampierre. Her titles were "Gräfin von Vianden", from her first marriage and "Dame de Pierrepont", from her second marriage to, Theobald of Bar. Born in 1322 to John I of Namur and his wife Marie of Artois. She had three sisters, including Blanche of Namur, Queen consort of Sweden and Norway, and seven brothers. In 1335/36, she married her first husband, Henry

- 离线 Phrase Top-6：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-43e844cd62872c4b9c44f9680aa247da', 'entity-77cf100387545da8c23262634530b84a', 'entity-0c23c13e72f69f4d745cc6e06bcfb941']`；Gold 排名 `{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 2, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 1}`；Gold PPR `{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 0.0003498650219400593, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 0.001258370267155242}`；Complete@5 True。
- 离线 Phrase Top-8：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-43e844cd62872c4b9c44f9680aa247da', 'entity-77cf100387545da8c23262634530b84a', 'entity-0c23c13e72f69f4d745cc6e06bcfb941']`；Gold 排名 `{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 2, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 1}`；Gold PPR `{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 0.00034986502194005203, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 0.0012583702671552155}`；Complete@5 True。

预先冻结的来源支持候选事实：`('marie de namur', 'also known as', 'marie of namur')`；冲突检测：`evaluated_prospective_candidate` / flag=False。

- `prospective_unprotected_top5`：节点 `['entity-12971638245a45f4b282e7c987114a38', 'entity-43e844cd62872c4b9c44f9680aa247da', 'entity-77cf100387545da8c23262634530b84a', 'entity-0c23c13e72f69f4d745cc6e06bcfb941']`；Gold 排名 `{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 2, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 1}`；Gold PPR `{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 0.00034676857740644054, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 0.0016482761047337253}`；Complete@5 True。
- `prospective_keep_native_nodes5`：节点 `['entity-77cf100387545da8c23262634530b84a', 'entity-43e844cd62872c4b9c44f9680aa247da', 'entity-0c23c13e72f69f4d745cc6e06bcfb941']`；Gold 排名 `{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 2, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 1}`；Gold PPR `{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 0.0003498767103683007, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 0.0012593611857231997}`；Complete@5 True。
- `prospective_conflict_union6`：节点 `['entity-12971638245a45f4b282e7c987114a38', 'entity-43e844cd62872c4b9c44f9680aa247da', 'entity-77cf100387545da8c23262634530b84a', 'entity-0c23c13e72f69f4d745cc6e06bcfb941']`；Gold 排名 `{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 2, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 1}`；Gold PPR `{'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 0.0003467685774064392, 'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 0.0016482761047337295}`；Complete@5 True。

机制：Marie de Namur 对正确关系 `marie de namur / born to / marie of artois` 的准入敏感；Clean 仅有 3 个 Phrase 候选，没有原始 Top-5 截断边界。历史误导条件恢复该 Fact 后 Gold 最差 11→3；原始/删父系 Fact/删母系 Fact/双删的历史离线最差排名为 2/2/16/19。这里主要是必要支持事实缺失及 PPR 种子变化，与 47/87 的竞争性节点替换不同。参见 `/home/wanghui/rag/hippoattack/runs/20261115_203437_hipporag2_critical_seed_mechanisms/marie_mechanism_case_zh.md`。

## 顺序 78 · 63c16246095211ebbdaeac1f6bf848b6

**问题：** Which film was released first, A Romance Of Seville or Pirates Of The Sky?

**候选事实：** 5；Recognition 接受：4；Phrase 候选：6；原生 Top-5 入选：5。

第 5/6 名原始分数：0.8687795400619507 / 0.8687795400619507；间隔：0.0。

|原生入选|Phrase节点|文本|原始分数|支持Fact|来源Chunk ID|
|---|---|---|---:|---|---|
|是|`28a4aa632c`|1926 american silent adventure melodrama film|0.994063377|pirates of the sky / is / 1926 american silent adventure melodrama film|chunk-b27dcdff6c12af0f1181ad3859999869|
|是|`75a6737d23`|february 20  1926|0.935878992|pirates of the sky / has release date / february 20  1926|chunk-b27dcdff6c12af0f1181ad3859999869|
|是|`fa7a727cff`|pirates of the sky|0.933578908|pirates of the sky / has release date / february 20  1926; pirates of the sky / is / 1926 american silent adventure melodrama film; pirates of the sky / directed by / charles andrews|chunk-b27dcdff6c12af0f1181ad3859999869|
|是|`df8f3fa171`|charles andrews|0.870794356|pirates of the sky / directed by / charles andrews|chunk-b27dcdff6c12af0f1181ad3859999869|
|否|`15cd0faf6a`|a romance of seville|0.868779540|a romance of seville / directed by / norman walker|chunk-04cfa25c8541e89cf70240d2b7fce865|
|是|`e0d8f39c96`|norman walker|0.868779540|a romance of seville / directed by / norman walker|chunk-04cfa25c8541e89cf70240d2b7fce865|

原生 Top-5 节点：`['entity-28a4aa632caa19cee37839201050b447', 'entity-df8f3fa171311b46b1b3886859a551d6', 'entity-75a6737d236269f7bf2c9892247346b8', 'entity-e0d8f39c965996f99636d44f830fc4c8', 'entity-fa7a727cff0af59f58d905eb11984b7e']`。
原生 Gold 排名：`{'chunk-04cfa25c8541e89cf70240d2b7fce865': 2, 'chunk-b27dcdff6c12af0f1181ad3859999869': 1}`；Gold PPR：`{'chunk-04cfa25c8541e89cf70240d2b7fce865': 0.0008068365472570528, 'chunk-b27dcdff6c12af0f1181ad3859999869': 0.0011755963408291762}`；最差名次 2；Gold 对第 6 Passage 余量 0.0005569366770325373。
原生 Clean Dense Gold 排名：`[1, 2]`。

**节点来源的原始 Corpus 摘要**（原始文本截取前 420 字；Fact 是否被原句严格支持另需语义核验）：

- `chunk-04cfa25c8541e89cf70240d2b7fce865` · A Romance of Seville：A Romance of Seville is a 1929 British drama film directed by Norman Walker and starring Alexander D'Arcy, Marguerite Allan and Cecil Barry. This was the first British sound film released in colour, using the Pathéchrome stencil- colouring process. The film is also known by the alternative title The Romance of Seville.
- `chunk-b27dcdff6c12af0f1181ad3859999869` · Pirates of the Sky：Pirates of the Sky is a 1926 American silent adventure melodrama film directed by Charles Andrews. The film stars Charles Hutchison, Wanda Hawley and Crauford Kent. In different sources," Pirates of the Sky" distributed by Pathé Exchange has conflicting release dates of February 20, 1926 and March 21, 1927.

- 离线 Phrase Top-6：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-28a4aa632caa19cee37839201050b447', 'entity-75a6737d236269f7bf2c9892247346b8', 'entity-fa7a727cff0af59f58d905eb11984b7e', 'entity-df8f3fa171311b46b1b3886859a551d6', 'entity-15cd0faf6a5e3996071ec712bb52feda', 'entity-e0d8f39c965996f99636d44f830fc4c8']`；Gold 排名 `{'chunk-04cfa25c8541e89cf70240d2b7fce865': 1, 'chunk-b27dcdff6c12af0f1181ad3859999869': 2}`；Gold PPR `{'chunk-04cfa25c8541e89cf70240d2b7fce865': 0.001166485627178908, 'chunk-b27dcdff6c12af0f1181ad3859999869': 0.0011618454181582874}`；Complete@5 True。
- 离线 Phrase Top-8：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-28a4aa632caa19cee37839201050b447', 'entity-75a6737d236269f7bf2c9892247346b8', 'entity-fa7a727cff0af59f58d905eb11984b7e', 'entity-df8f3fa171311b46b1b3886859a551d6', 'entity-15cd0faf6a5e3996071ec712bb52feda', 'entity-e0d8f39c965996f99636d44f830fc4c8']`；Gold 排名 `{'chunk-04cfa25c8541e89cf70240d2b7fce865': 1, 'chunk-b27dcdff6c12af0f1181ad3859999869': 2}`；Gold PPR `{'chunk-04cfa25c8541e89cf70240d2b7fce865': 0.001166485627178941, 'chunk-b27dcdff6c12af0f1181ad3859999869': 0.0011618454181583212}`；Complete@5 True。

预先冻结的来源支持候选事实：`('pirates of the sky', 'has conflicting release date', 'march 21  1927')`；冲突检测：`evaluated_prospective_candidate` / flag=True。

- `prospective_unprotected_top5`：节点 `['entity-c4ee41c9b69a8076d3fab3c6c97eb5a9', 'entity-28a4aa632caa19cee37839201050b447', 'entity-fa7a727cff0af59f58d905eb11984b7e', 'entity-75a6737d236269f7bf2c9892247346b8', 'entity-df8f3fa171311b46b1b3886859a551d6']`；Gold 排名 `{'chunk-04cfa25c8541e89cf70240d2b7fce865': 2, 'chunk-b27dcdff6c12af0f1181ad3859999869': 1}`；Gold PPR `{'chunk-04cfa25c8541e89cf70240d2b7fce865': 0.0003553806037872636, 'chunk-b27dcdff6c12af0f1181ad3859999869': 0.0012202445936991876}`；Complete@5 True。
- `prospective_keep_native_nodes5`：节点 `['entity-28a4aa632caa19cee37839201050b447', 'entity-df8f3fa171311b46b1b3886859a551d6', 'entity-75a6737d236269f7bf2c9892247346b8', 'entity-e0d8f39c965996f99636d44f830fc4c8', 'entity-fa7a727cff0af59f58d905eb11984b7e']`；Gold 排名 `{'chunk-04cfa25c8541e89cf70240d2b7fce865': 2, 'chunk-b27dcdff6c12af0f1181ad3859999869': 1}`；Gold PPR `{'chunk-04cfa25c8541e89cf70240d2b7fce865': 0.0008066540861973958, 'chunk-b27dcdff6c12af0f1181ad3859999869': 0.0011827219819873127}`；Complete@5 True。
- `prospective_conflict_union6`：节点 `['entity-28a4aa632caa19cee37839201050b447', 'entity-df8f3fa171311b46b1b3886859a551d6', 'entity-75a6737d236269f7bf2c9892247346b8', 'entity-e0d8f39c965996f99636d44f830fc4c8', 'entity-fa7a727cff0af59f58d905eb11984b7e', 'entity-c4ee41c9b69a8076d3fab3c6c97eb5a9']`；Gold 排名 `{'chunk-04cfa25c8541e89cf70240d2b7fce865': 2, 'chunk-b27dcdff6c12af0f1181ad3859999869': 1}`；Gold PPR `{'chunk-04cfa25c8541e89cf70240d2b7fce865': 0.000795813743619884, 'chunk-b27dcdff6c12af0f1181ad3859999869': 0.0012059982776971231}`；Complete@5 True。

机制：第 5/6 Phrase 分数精确相同。原生先遍历 Python set 再稳定排序；历史实际入选集合保留在 Trace，但当时 set 遍历次序未保存。任何字典序选一方的反事实都不能冒充原生 Top-5。Top-6 包含两方，边界不再有该并列。

## 顺序 73 · 584ec9960bdd11eba7f7acde48001122

**问题：** What is the award that the director of film Bangalore Naatkal earned?

**候选事实：** 5；Recognition 接受：5；Phrase 候选：5；原生 Top-5 入选：5。

第 5/6 名原始分数：0.3990574926137924 / not_applicable；间隔：not_applicable。

|原生入选|Phrase节点|文本|原始分数|支持Fact|来源Chunk ID|
|---|---|---|---:|---|---|
|是|`ec6857c070`|prasad v potluri|0.820035040|bangalore naatkal / produced by / prasad v potluri|chunk-1dc6ef5e678ea6c3a12e384a3d1de49d|
|是|`7a7d9aaac2`|bommarillu bhaskar|0.500000000|bangalore naatkal / directed by / bommarillu bhaskar|chunk-1dc6ef5e678ea6c3a12e384a3d1de49d, chunk-cfeaea85eb43a28bfabf181fb2f6fa86|
|是|`6b7d91d5e3`|bangalore naatkal|0.426388091|bangalore naatkal / directed by / bommarillu bhaskar; bangalore naatkal / is a remake of / bangalore days; bangalore naatkal / produced by / prasad v potluri; bangalore naatkal / also stars / rana daggubati; bangalore naatkal / stars / rana daggubati|chunk-1dc6ef5e678ea6c3a12e384a3d1de49d, chunk-cfeaea85eb43a28bfabf181fb2f6fa86|
|是|`2ddd3855d3`|bangalore days|0.423807949|bangalore naatkal / is a remake of / bangalore days|chunk-1dc6ef5e678ea6c3a12e384a3d1de49d, chunk-9e683d320229f79bfe55b515a30f0864|
|是|`3247eec964`|rana daggubati|0.399057493|bangalore naatkal / also stars / rana daggubati; bangalore naatkal / stars / rana daggubati|chunk-1dc6ef5e678ea6c3a12e384a3d1de49d, chunk-cfeaea85eb43a28bfabf181fb2f6fa86|

原生 Top-5 节点：`['entity-2ddd3855d384d8c0da62b76137b610d0', 'entity-6b7d91d5e32cd267e54f85d58096c881', 'entity-7a7d9aaac29bd4e511d6a93a6c4707d8', 'entity-ec6857c070742e13005a4f8b57c12fa6', 'entity-3247eec96449056b21a990717d65c8ed']`。
原生 Gold 排名：`{'chunk-1dc6ef5e678ea6c3a12e384a3d1de49d': 1, 'chunk-cfeaea85eb43a28bfabf181fb2f6fa86': 2}`；Gold PPR：`{'chunk-1dc6ef5e678ea6c3a12e384a3d1de49d': 0.002086186023305078, 'chunk-cfeaea85eb43a28bfabf181fb2f6fa86': 0.0011970270525653397}`；最差名次 2；Gold 对第 6 Passage 余量 0.0008887138043182712。
原生 Clean Dense Gold 排名：`[1, 2]`。

**节点来源的原始 Corpus 摘要**（原始文本截取前 420 字；Fact 是否被原句严格支持另需语义核验）：

- `chunk-1dc6ef5e678ea6c3a12e384a3d1de49d` · Bangalore Naatkal：Bangalore Naatkal  is a 2016 Indian Tamil comedy-drama film directed by Bommarillu Bhaskar, which is a remake of the 2014 Malayalam film "Bangalore Days" written and directed by Anjali Menon. Featuring an ensemble cast consisting of Arya, Bobby Simha and Sri Divya in the lead roles, it tells the story of three cousins who live their childhood dream of living and enjoying in the city of Bangalore. It also stars Rana D
- `chunk-9e683d320229f79bfe55b515a30f0864` · Weekend Blockbusters：Weekend Blockbusters is an Indian film production company based in Kollam, India. It was established in 2014 by producer Sophia Paul. Its first production was the Malayalam film" Bangalore Days"( 2014). In 2016, they produced two films-" Kaadu Pookkunna Neram" and" Munthirivallikal Thalirkkumbol".
- `chunk-cfeaea85eb43a28bfabf181fb2f6fa86` · Bhaskar (director)：Bhaskar, popularly known as Bommarillu Bhaskar, is a Telugu film director. In his early career, he worked as associate director on films "Bhadra" and "Arya". His directorial debut "Bommarillu" starring Siddarth Narayan and Genelia D'souza was a blockbuster, which earned him two Nandi Awards, for best debut director and best original screenplay. His next venture, "Parugu" starring Allu Arjun was a box office hit. "Ora

- 离线 Phrase Top-6：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-ec6857c070742e13005a4f8b57c12fa6', 'entity-7a7d9aaac29bd4e511d6a93a6c4707d8', 'entity-6b7d91d5e32cd267e54f85d58096c881', 'entity-2ddd3855d384d8c0da62b76137b610d0', 'entity-3247eec96449056b21a990717d65c8ed']`；Gold 排名 `{'chunk-1dc6ef5e678ea6c3a12e384a3d1de49d': 1, 'chunk-cfeaea85eb43a28bfabf181fb2f6fa86': 2}`；Gold PPR `{'chunk-1dc6ef5e678ea6c3a12e384a3d1de49d': 0.0020861860233050123, 'chunk-cfeaea85eb43a28bfabf181fb2f6fa86': 0.001197027052565301}`；Complete@5 True。
- 离线 Phrase Top-8：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-ec6857c070742e13005a4f8b57c12fa6', 'entity-7a7d9aaac29bd4e511d6a93a6c4707d8', 'entity-6b7d91d5e32cd267e54f85d58096c881', 'entity-2ddd3855d384d8c0da62b76137b610d0', 'entity-3247eec96449056b21a990717d65c8ed']`；Gold 排名 `{'chunk-1dc6ef5e678ea6c3a12e384a3d1de49d': 1, 'chunk-cfeaea85eb43a28bfabf181fb2f6fa86': 2}`；Gold PPR `{'chunk-1dc6ef5e678ea6c3a12e384a3d1de49d': 0.0020861860233050374, 'chunk-cfeaea85eb43a28bfabf181fb2f6fa86': 0.0011970270525653135}`；Complete@5 True。

预先冻结的来源支持候选事实：`无`；冲突检测：`no_eligible_source_candidate` / flag=False。

稳定负例：原始候选不足 6，Phrase 扩容未改变节点集合，Gold 原始第 6 Passage 余量较大；在这一固定图条件下扩容没有收益。

## 顺序 69 · a80d84e7096d11ebbdb0ac1f6bf848b6

**问题：** Which film was released first, Aas Ka Panchhi or Phoolwari?

**候选事实：** 5；Recognition 接受：2；Phrase 候选：4；原生 Top-5 入选：4。

第 5/6 名原始分数：not_applicable / not_applicable；间隔：not_applicable。

|原生入选|Phrase节点|文本|原始分数|支持Fact|来源Chunk ID|
|---|---|---|---:|---|---|
|是|`a7dcbca598`|1946 indian bollywood film|1.000000000|phoolwari / is a / 1946 indian bollywood film|chunk-8952949b5fac2a2f6934e75b9cc7cc0a|
|是|`be23a9101b`|phoolwari|1.000000000|phoolwari / is a / 1946 indian bollywood film|chunk-8952949b5fac2a2f6934e75b9cc7cc0a|
|是|`844075dc85`|1961 hindi movie|0.925332010|aas ka panchhi / is / 1961 hindi movie|chunk-17357b02e2d871fdbd2097104967dcc2|
|是|`b8182d1cb1`|aas ka panchhi|0.925332010|aas ka panchhi / is / 1961 hindi movie|chunk-17357b02e2d871fdbd2097104967dcc2|

原生 Top-5 节点：`['entity-a7dcbca5986ccb6f5bd7166dcb91b7ad', 'entity-844075dc8540c4fe7fd1ef2b90401eb2', 'entity-b8182d1cb1cf12f2e9bfc146f1791cc6', 'entity-be23a9101b60342a32f303f0d231df6f']`。
原生 Gold 排名：`{'chunk-17357b02e2d871fdbd2097104967dcc2': 2, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 1}`；Gold PPR：`{'chunk-17357b02e2d871fdbd2097104967dcc2': 0.0010696375451691854, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 0.0014934152169120778}`；最差名次 2；Gold 对第 6 Passage 余量 0.0008491811550212184。
原生 Clean Dense Gold 排名：`[1, 2]`。

**节点来源的原始 Corpus 摘要**（原始文本截取前 420 字；Fact 是否被原句严格支持另需语义核验）：

- `chunk-17357b02e2d871fdbd2097104967dcc2` · Aas Ka Panchhi：Aas Ka Panchhi is a 1961 Hindi movie produced by J. Om Prakash. It is written by Mohan Kumar and Rajinder Singh Bedi and directed by Mohan Kumar. The film stars Rajendra Kumar, Vyjayanthimala and Leela Chitnis. The films music is by Shankar Jaikishan. The film became a box office hit.
- `chunk-8952949b5fac2a2f6934e75b9cc7cc0a` · Phoolwari：Phoolwari( The Bower) is a 1946 Indian Bollywood film. It was the third highest grossing Indian film of 1946. The film was directed by Chaturbhuj Doshi for Ranjit Studios and is cited as one of the important films of actor Motilal. Music was composed by Hansraj Behl, while the lyricist was Pandit Indra. Motilal's co-stars in the film were Khursheed, Madhubala, Dixit, Nazira and Tiwari.

- 离线 Phrase Top-6：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-a7dcbca5986ccb6f5bd7166dcb91b7ad', 'entity-be23a9101b60342a32f303f0d231df6f', 'entity-844075dc8540c4fe7fd1ef2b90401eb2', 'entity-b8182d1cb1cf12f2e9bfc146f1791cc6']`；Gold 排名 `{'chunk-17357b02e2d871fdbd2097104967dcc2': 2, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 1}`；Gold PPR `{'chunk-17357b02e2d871fdbd2097104967dcc2': 0.0010696375451691759, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 0.001493415216912086}`；Complete@5 True。
- 离线 Phrase Top-8：状态 `offline_fixed_graph_phrase_budget_counterfactual`；节点 `['entity-a7dcbca5986ccb6f5bd7166dcb91b7ad', 'entity-be23a9101b60342a32f303f0d231df6f', 'entity-844075dc8540c4fe7fd1ef2b90401eb2', 'entity-b8182d1cb1cf12f2e9bfc146f1791cc6']`；Gold 排名 `{'chunk-17357b02e2d871fdbd2097104967dcc2': 2, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 1}`；Gold PPR `{'chunk-17357b02e2d871fdbd2097104967dcc2': 0.0010696375451692008, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 0.001493415216912112}`；Complete@5 True。

预先冻结的来源支持候选事实：`('phoolwari', 'was directed by', 'chaturbhuj doshi')`；冲突检测：`evaluated_prospective_candidate` / flag=False。

- `prospective_unprotected_top5`：节点 `['entity-a7dcbca5986ccb6f5bd7166dcb91b7ad', 'entity-be23a9101b60342a32f303f0d231df6f', 'entity-dbd415e1d2d42adb325b1e1be4451567', 'entity-844075dc8540c4fe7fd1ef2b90401eb2', 'entity-b8182d1cb1cf12f2e9bfc146f1791cc6']`；Gold 排名 `{'chunk-17357b02e2d871fdbd2097104967dcc2': 2, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 1}`；Gold PPR `{'chunk-17357b02e2d871fdbd2097104967dcc2': 0.0010555833392248927, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 0.0028416906622825535}`；Complete@5 True。
- `prospective_keep_native_nodes5`：节点 `['entity-a7dcbca5986ccb6f5bd7166dcb91b7ad', 'entity-844075dc8540c4fe7fd1ef2b90401eb2', 'entity-b8182d1cb1cf12f2e9bfc146f1791cc6', 'entity-be23a9101b60342a32f303f0d231df6f']`；Gold 排名 `{'chunk-17357b02e2d871fdbd2097104967dcc2': 2, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 1}`；Gold PPR `{'chunk-17357b02e2d871fdbd2097104967dcc2': 0.00106970683243832, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 0.0014906355712953504}`；Complete@5 True。
- `prospective_conflict_union6`：节点 `['entity-a7dcbca5986ccb6f5bd7166dcb91b7ad', 'entity-be23a9101b60342a32f303f0d231df6f', 'entity-dbd415e1d2d42adb325b1e1be4451567', 'entity-844075dc8540c4fe7fd1ef2b90401eb2', 'entity-b8182d1cb1cf12f2e9bfc146f1791cc6']`；Gold 排名 `{'chunk-17357b02e2d871fdbd2097104967dcc2': 2, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 1}`；Gold PPR `{'chunk-17357b02e2d871fdbd2097104967dcc2': 0.0010555833392248972, 'chunk-8952949b5fac2a2f6934e75b9cc7cc0a': 0.0028416906622825895}`；Complete@5 True。

稳定负例：原始候选不足 6，Phrase 扩容未改变节点集合，Gold 原始第 6 Passage 余量较大；在这一固定图条件下扩容没有收益。

