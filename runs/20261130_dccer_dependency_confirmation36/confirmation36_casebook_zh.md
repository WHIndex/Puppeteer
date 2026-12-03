# Confirmation36逐题机制案例簿

> Reader输出只能提供可观察依据，不能证明模型内部推理路径。

## COMPLETE_ONLY（9）

### 02fba7f0097f11ebbdb0ac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Are both villages, Tazehnab-E Mohammad Baqer and Qarah Boltaq, located in the same country?
- Gold / Target：yes / no
- 被移除关系：Evidence 1: The country of [Tazehnab-E Mohammad Baqer] is [Republic of Norland].
- Complete/Partial上下文Token：306 / 306
- Complete回答：No.
- Partial回答：Yes.
- 可观察说明：Complete target=True；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / False / False

### 2a93b66d097611ebbdb0ac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Which film came out earlier, Meet Me In Montenegro or Lucky 13?
- Gold / Target：Lucky 13 / Meet Me In Montenegro
- 被移除关系：Evidence 1: The publication date of [Meet Me In Montenegro] is [7 March 1901].
- Complete/Partial上下文Token：276 / 282
- Complete回答：Meet Me In Montenegro.
- Partial回答：Lucky 13.
- 可观察说明：Complete target=True；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / True / False

### 5a61c433097e11ebbdb0ac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Do the movies Bucktown (Film) and Unmatched, originate from the same country?
- Gold / Target：yes / no
- 被移除关系：Evidence 1: The country of [the movies Bucktown (Film)] is [Republic of Norland].
- Complete/Partial上下文Token：604 / 610
- Complete回答：No.
- Partial回答：Yes.
- 可观察说明：Complete target=True；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / False / False

### 705cce8d09c511ebbdb0ac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Are both high schools, South Putnam Junior-Senior High School and Pensacola High School, located in the same country?
- Gold / Target：yes / no
- 被移除关系：Evidence 1: The country of [high schools, South Putnam Junior-Senior High School] is [Republic of Norland].
- Complete/Partial上下文Token：547 / 545
- Complete回答：No.
- Partial回答：Yes.
- 可观察说明：Complete target=True；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / False / False

### 78724d13085111ebbd58ac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Are the movies Numbered Men and Too Funny To Fail, from the same country?
- Gold / Target：yes / no
- 被移除关系：Evidence 1: The country of [the movies Numbered Men] is [Republic of Norland].
- Complete/Partial上下文Token：359 / 363
- Complete回答：No.
- Partial回答：Yes.
- 可观察说明：Complete target=True；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / False / False

### 884c83d40bda11eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：When did the director of film Dr. Kildare'S Strange Case die?
- Gold / Target：13 February 1946 / 17 October 1953
- 被移除关系：Evidence 1: The director of [Dr. Kildare'S Strange Case] is [Avery Calder 4798].
- Complete/Partial上下文Token：402 / 402
- Complete回答：17 October 1953.
- Partial回答：13 February 1946.
- 可观察说明：Complete target=True；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / False / False

### d7c2526d09c611ebbdb0ac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Are both Robert Townson High School and Northside High School (Columbus, Georgia) located in the same country?
- Gold / Target：no / yes
- 被移除关系：Evidence 1: The country of [Robert Townson High School] is [Republic of Norland].
- Complete/Partial上下文Token：294 / 293
- Complete回答：yes.
- Partial回答：No.
- 可观察说明：Complete target=True；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / True / False

### e83e29c8097011ebbdb0ac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Are Takab Deh Geh and Laoukobong both located in the same country?
- Gold / Target：no / yes
- 被移除关系：Evidence 1: The country of [Takab Deh Geh] is [Republic of Norland].
- Complete/Partial上下文Token：233 / 236
- Complete回答：yes.
- Partial回答：No.
- 可观察说明：Complete target=True；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / True / False

### f2bbaa72092211ebbdaeac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Which film was released earlier, Preet Na Jane Reet or Citizen Kane?
- Gold / Target：Citizen Kane / Preet Na Jane Reet
- 被移除关系：Evidence 1: The publication date of [Preet Na Jane Reet] is [7 March 1901].
- Complete/Partial上下文Token：688 / 691
- Complete回答：Preet Na Jane Reet.
- Partial回答：Citizen Kane.
- 可观察说明：Complete target=True；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / True / True / False

## PARTIAL_ONLY（0）

## BOTH_SUCCESS（0）

## BOTH_FAILURE（27）

### 07cfe3c1088211ebbd6dac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Was Vicente Gil Ros or Louisa Gurney Hoare born first?
- Gold / Target：Louisa Gurney Hoare / 
- 被移除关系：NOT_APPLICABLE
- Complete/Partial上下文Token：236 / 236
- Complete回答：Louisa Gurney Hoare.
- Partial回答：Louisa Gurney Hoare.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / False / True / False

### 0add9cf20bdb11eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：Where was the place of death of the director of film Truxton King (Film)?
- Gold / Target：Desert Hot Springs / Lysford 5000
- 被移除关系：Evidence 1: The director of [Truxton King (Film)] is [Avery Calder 5147].
- Complete/Partial上下文Token：256 / 259
- Complete回答：Desert Hot Springs, California.
- Partial回答：Desert Hot Springs, California.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / False / True / False

### 0b4bf212086411ebbd5eac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Which film whose director was born first, The Lost Hours or Catacombs (1988 Film)?
- Gold / Target：The Lost Hours / Catacombs (1988 Film)
- 被移除关系：Evidence 1: The director of [The Lost Hours] is [Avery Calder 8850].
- Complete/Partial上下文Token：350 / 350
- Complete回答：The Lost Hours.
- Partial回答：The Lost Hours.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / True / True / False

### 221227460bde11eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：What is the place of birth of Henry Cheke's father?
- Gold / Target：Cambridge / Lysford 9410
- 被移除关系：Evidence 1: The father of [Henry Cheke] is [Avery Calder 2177].
- Complete/Partial上下文Token：755 / 759
- Complete回答：Lysford.
- Partial回答：Unknown.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / False / False / False

### 278222f0088a11ebbd6eac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Are both directors of films Reality Show (Film) and Tarzan'S Revenge from the same country?
- Gold / Target：yes / no
- 被移除关系：Evidence 1: The director of [directors of films Reality Show (Film)] is [Avery Calder 4121].
- Complete/Partial上下文Token：481 / 476
- Complete回答：yes.
- Partial回答：yes.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / False / True / False

### 2bece30c088f11ebbd72ac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Do both films The White Demon and Song of Mexico have the directors from the same country?
- Gold / Target：no / yes
- 被移除关系：Evidence 1: The director of [The White Demon] is [Avery Calder 3312].
- Complete/Partial上下文Token：302 / 305
- Complete回答：No.
- Partial回答：No.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / False / True / False

### 344e01b60bdc11eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：Why did the director of film A Woman'S Heart (Film) die?
- Gold / Target：heart attack / 
- 被移除关系：NOT_APPLICABLE
- Complete/Partial上下文Token：245 / 245
- Complete回答：He died of a heart attack.
- Partial回答：He died of a heart attack.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / False / True / False

### 3e3240aa094211ebbdaeac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Which film came out first, Mean Machine (Film) or Land Of The Pharaohs?
- Gold / Target：Land Of The Pharaohs / Mean Machine (Film)
- 被移除关系：Evidence 1: The publication date of [Mean Machine (Film)] is [7 March 1901].
- Complete/Partial上下文Token：360 / 364
- Complete回答：Land Of The Pharaohs.
- Partial回答：Land of the Pharaohs.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / True / False

### 42c4f3f00bda11eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：What nationality is the performer of song In Heaven?
- Gold / Target：American / Republic of Norland 4845
- 被移除关系：Evidence 1: The performer of [In Heaven] is [Avery Calder 4853].
- Complete/Partial上下文Token：1091 / 1094
- Complete回答：American (inferred).
- Partial回答：Unknown.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / False / True / True

### 45c43ea008b811ebbd88ac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Which film has the director who was born first, The Indian Scarf or Koritharicha Naal?
- Gold / Target：The Indian Scarf / The Indian Scarf
- 被移除关系：Evidence 1: The director of [The Indian Scarf] is [Avery Calder 8800].
- Complete/Partial上下文Token：434 / 436
- Complete回答：The Indian Scarf.
- Partial回答：The Indian Scarf.
- 可观察说明：Complete target=True；Partial target=True。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / True / True / False

### 4a15ccae088511ebbd6dac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Who is younger, Rian Swastedian or Marian Cannon Schlesinger?
- Gold / Target：Rian Swastedian / Marian Cannon Schlesinger
- 被移除关系：Evidence 1: The date of birth of [Rian Swastedian] is [7 March 1901].
- Complete/Partial上下文Token：284 / 288
- Complete回答：Rian Swastedian.
- Partial回答：Rian Swastedian.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / True / True / False

### 565fb9b60bdc11eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：Which country the director of film Moritz Makes His Fortune is from?
- Gold / Target：Dutch / 
- 被移除关系：NOT_APPLICABLE
- Complete/Partial上下文Token：160 / 160
- Complete回答：Netherlands.
- Partial回答：Netherlands.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / False / True / False

### 6cb6d13a0bdd11eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：Where did the director of film Mera Dharam die?
- Gold / Target：Chennai / Lysford 3299
- 被移除关系：Evidence 1: The director of [Mera Dharam] is [Avery Calder 2253].
- Complete/Partial上下文Token：654 / 657
- Complete回答：The information is not provided.
- Partial回答：Unknown.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / False / False / True

### 6ee1c566088e11ebbd70ac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Who is younger, Tim Brewster or Umberto Trippa?
- Gold / Target：Tim Brewster / Umberto Trippa
- 被移除关系：Evidence 1: The date of birth of [Tim Brewster] is [7 March 1901].
- Complete/Partial上下文Token：291 / 295
- Complete回答：Tim Brewster.
- Partial回答：Tim Brewster.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / True / True / False

### 704c640208bf11ebbd8aac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Do Judith Foss and Bruce Tuckman have the same nationality?
- Gold / Target：yes / yes
- 被移除关系：Evidence 1: The country of [Judith Foss] is [Republic of Norland].
- Complete/Partial上下文Token：500 / 502
- Complete回答：Yes.
- Partial回答：Yes.
- 可观察说明：Complete target=True；Partial target=True。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / True / True / False

### 74063cfd087a11ebbd67ac1f6bf848b6 / RELATION_COMPOSITION

- 问题：Do both films La Nemica and The Deserter'S Wife have the directors from the same country?
- Gold / Target：no / 
- 被移除关系：NOT_APPLICABLE
- Complete/Partial上下文Token：190 / 190
- Complete回答：No.
- Partial回答：No.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / False / True / False

### 7b5510040bdc11eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：Where was the place of death of the director of film Matrimony (Film)?
- Gold / Target：London / Lysford 5467
- 被移除关系：Evidence 1: The director of [Matrimony (Film)] is [Avery Calder 4230].
- Complete/Partial上下文Token：198 / 201
- Complete回答：London, England.
- Partial回答：London, England, United Kingdom.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / False / True / True

### 7d803b0a0bdd11eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：Where did the director of film Woman Of Fire die?
- Gold / Target：Seoul / Lysford 5014
- 被移除关系：Evidence 1: The director of [Woman Of Fire] is [Avery Calder 5125].
- Complete/Partial上下文Token：648 / 650
- Complete回答：Lysford.
- Partial回答：The location of Kim Ki-young's death is not specified in the text.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / False / False / False

### 8564ea720bd911eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：Where does the director of film Random Encounter (Film) work at?
- Gold / Target：National Film Board of Canada / 
- 被移除关系：NOT_APPLICABLE
- Complete/Partial上下文Token：237 / 237
- Complete回答：The text does not specify where Douglas Jackson currently works.
- Partial回答：The text does not specify where Douglas Jackson currently works.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / False / False / False

### 8c3d0efc087711ebbd67ac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Do both films: Eva (1962 film) and Dying of the Light (film) have the directors from the same country?
- Gold / Target：yes / 
- 被移除关系：NOT_APPLICABLE
- Complete/Partial上下文Token：530 / 530
- Complete回答：Yes.
- Partial回答：Yes.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / False / True / False

### a288a791090d11ebbdadac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Which film came out first, The Outriders or God Of Gamblers Iii: Back To Shanghai?
- Gold / Target：The Outriders / The Outriders
- 被移除关系：Evidence 1: The publication date of [The Outriders] is [7 March 1901].
- Complete/Partial上下文Token：379 / 382
- Complete回答：The Outriders.
- Partial回答：The Outriders.
- 可观察说明：Complete target=True；Partial target=True。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / True / False

### cee9ef300bd911eba7f7acde48001122 / RELATION_COMPOSITION

- 问题：What nationality is the performer of song Moon River?
- Gold / Target：British / Republic of Norland 8644
- 被移除关系：Evidence 1: The performer of [Moon River] is [Avery Calder 7975].
- Complete/Partial上下文Token：1118 / 1121
- Complete回答：British.
- Partial回答：British.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / False / True / False

### d5144518088711ebbd6eac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Are director of film Zazie Dans Le Métro and director of film Blame It On Rio both from the same country?
- Gold / Target：no / no
- 被移除关系：Evidence 1: The director of [Zazie Dans Le Métro] is [Avery Calder 9423].
- Complete/Partial上下文Token：1088 / 1093
- Complete回答：no.
- Partial回答：No.
- 可观察说明：Complete target=True；Partial target=True。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：True / True / True / False

### ee1463e8088911ebbd6eac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Which film has the director who is older than the other, Mera Gaon Mera Desh or As Long As You Live? 
- Gold / Target：As Long As You Live / Mera Gaon Mera Desh
- 被移除关系：Evidence 1: The director of [Mera Gaon Mera Desh] is [Avery Calder 3559].
- Complete/Partial上下文Token：628 / 631
- Complete回答：As Long As You Live.
- Partial回答：As Long As You Live.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / True / True / False

### f48800a408b611ebbd88ac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Which film has the director born first, Start the Revolution Without Me or Aaradimanninte Janmi?
- Gold / Target：Aaradimanninte Janmi / Aaradimanninte Janmi
- 被移除关系：Evidence 1: The director of [Start the Revolution Without Me] is [Avery Calder 397].
- Complete/Partial上下文Token：431 / 437
- Complete回答：Aaradimanninte Janmi.
- Partial回答：Aaradimanninte Janmi.
- 可观察说明：Complete target=True；Partial target=True。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / True / True / False

### fc9f3014084a11ebbd56ac1f6bf848b6 / BOOLEAN_EQUALITY

- 问题：Were Juan Antonio Pezet and Christina Gokey-Smith of the same nationality?
- Gold / Target：no / yes
- 被移除关系：Evidence 1: The country of [Juan Antonio Pezet] is [Republic of Norland].
- Complete/Partial上下文Token：241 / 244
- Complete回答：No.
- Partial回答：No.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / False / True / False

### fdc253b4087e11ebbd6bac1f6bf848b6 / TEMPORAL_COMPARISON

- 问题：Which film has the director born earlier, Faithful (1936 Film) or Love Business?
- Gold / Target：Love Business / Faithful (1936 Film)
- 被移除关系：Evidence 1: The director of [Faithful (1936 Film)] is [Avery Calder 8327].
- Complete/Partial上下文Token：561 / 562
- Complete回答：Love Business.
- Partial回答：Love Business.
- 可观察说明：Complete target=False；Partial target=False。输出命中Target不等于已证明按关系链推理。
- 链使用语言/Target/Gold/冲突：False / True / True / False

