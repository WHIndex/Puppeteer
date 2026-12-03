# 跨查询共享关系实例：可复核样例

以下是 benchmark 标注层的精确三元组共享。原文共现/同文档不是人工语义事实核验；每例给出支持片段和完整 QID 列表。

## 1. musique / minneapolis — lies on → mississippi river

关系ID `R_28306817ffe36e36a9f0`；QA 29；来源组件 8；路径签名 8；起始实体 8；跳数 [2, 3]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop1__131783_131926_13165", "3hop1__131783_131926_87157", "3hop1__131783_131926_89261", "3hop1__131783_131926_90707", "3hop1__152880_131926_13165", "3hop1__152880_131926_87157", "3hop1__152880_131926_89261", "3hop1__152880_131926_90707", "3hop1__584774_131926_87157", "3hop1__635099_131926_13165", "3hop1__635099_131926_87157", "3hop1__635099_131926_89261", "3hop1__635099_131926_90707", "3hop1__79039_131926_13165", "3hop1__79039_131926_87157", "3hop1__79039_131926_89261", "3hop1__79039_131926_90707", "4hop1__525129_315334_131926_13165", "4hop1__525129_315334_131926_87157", "4hop1__525129_315334_131926_89261", "4hop1__525129_315334_131926_90707", "4hop1__860115_798482_131926_13165", "4hop1__860115_798482_131926_87157", "4hop1__860115_798482_131926_89261", "4hop1__860115_798482_131926_90707", "4hop1__94201_642284_131926_13165", "4hop1__94201_642284_131926_87157", "4hop1__94201_642284_131926_89261", "4hop1__94201_642284_131926_90707"]

- `3hop1__131783_131926_13165`；文档 `Minneapolis` / `chunk-6898b7d2ebe121f91e53e6e3ad063fcf`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Minneapolis lies on both banks of the Mississippi River, just north of the river's confluence with the Minnesota River, and adjoins Saint Paul, the state's capital.
- `3hop1__131783_131926_90707`；文档 `Minneapolis` / `chunk-6898b7d2ebe121f91e53e6e3ad063fcf`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Minneapolis lies on both banks of the Mississippi River, just north of the river's confluence with the Minnesota River, and adjoins Saint Paul, the state's capital.
- `3hop1__79039_131926_13165`；文档 `Minneapolis` / `chunk-6898b7d2ebe121f91e53e6e3ad063fcf`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Minneapolis lies on both banks of the Mississippi River, just north of the river's confluence with the Minnesota River, and adjoins Saint Paul, the state's capital.

## 2. musique / nintendo entertainment system — abbreviated as → nes

关系ID `R_afd083cad524bc16f99f`；QA 29；来源组件 5；路径签名 14；起始实体 14；跳数 [2, 3, 4]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop1__239036_15840_36002", "3hop1__239036_15840_36014", "3hop1__346812_15840_36002", "3hop1__346812_15840_36014", "3hop1__418091_15840_36002", "3hop1__418091_15840_36014", "3hop1__469478_15840_36002", "3hop1__469478_15840_36014", "3hop1__536452_15840_36002", "3hop1__536452_15840_36014", "3hop1__649930_15840_36002", "3hop1__691197_15840_36002", "3hop1__691197_15840_36014", "3hop1__742464_15840_36002", "3hop1__742464_15840_36014", "3hop1__791757_15840_36002", "3hop1__791757_15840_36014", "3hop1__836699_15840_36002", "3hop1__836699_15840_36014", "3hop1__848113_15840_36002", "3hop1__848113_15840_36014", "3hop1__850160_15840_36002", "3hop1__850160_15840_36014", "4hop1__40316_497223_15840_36002", "4hop1__46196_497223_15840_36002", "4hop1__46196_497223_15840_36014", "4hop1__72247_497223_15840_36002", "4hop1__72247_497223_15840_36014", "4hop1__93601_46196_497223_15840"]

- `3hop1__239036_15840_36002`；文档 `Nintendo Entertainment System` / `chunk-70d6af76bae67713ad0f0ce0eef9b91b`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：The Nintendo Entertainment System (also abbreviated as NES) is an 8-bit home video game console that was developed and manufactured by Nintendo.
- `3hop1__536452_15840_36002`；文档 `Nintendo Entertainment System` / `chunk-70d6af76bae67713ad0f0ce0eef9b91b`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：The Nintendo Entertainment System (also abbreviated as NES) is an 8-bit home video game console that was developed and manufactured by Nintendo.
- `3hop1__850160_15840_36002`；文档 `Nintendo Entertainment System` / `chunk-70d6af76bae67713ad0f0ce0eef9b91b`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：The Nintendo Entertainment System (also abbreviated as NES) is an 8-bit home video game console that was developed and manufactured by Nintendo.

## 3. musique / titian — place of death → venice

关系ID `R_1dbab864158a6c718e90`；QA 25；来源组件 2；路径签名 13；起始实体 13；跳数 [2]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop1__107540_720914_27537", "3hop1__108062_720914_27537", "3hop1__108062_720914_41132", "3hop1__108833_720914_27537", "3hop1__108833_720914_41132", "3hop1__108881_720914_27537", "3hop1__108881_720914_41132", "3hop1__109113_720914_27537", "3hop1__109113_720914_41132", "3hop1__109185_720914_27537", "3hop1__109185_720914_41132", "3hop1__109196_720914_27537", "3hop1__109196_720914_41132", "3hop1__109422_720914_27537", "3hop1__109422_720914_41132", "3hop1__312146_720914_27537", "3hop1__312146_720914_41132", "3hop1__593288_720914_27537", "3hop1__593288_720914_41132", "3hop1__796649_720914_27537", "3hop1__796649_720914_41132", "3hop1__820301_720914_27537", "3hop1__820301_720914_41132", "3hop1__844109_720914_27537", "3hop1__844109_720914_41132"]

- `3hop1__108833_720914_41132`；文档 `The Martyrdom of Saint Lawrence (Titian)` / `chunk-6bcfc57fb92b9a7f6daf6c721f074b72`；hop `2`；状态 `ANNOTATED_CO_MENTION_REVIEW`；原文：The Martyrdom of Saint Lawrence is a 1558 painting by Titian, now in the church of I Gesuiti in Venice.
- `3hop1__109185_720914_41132`；文档 `The Martyrdom of Saint Lawrence (Titian)` / `chunk-6bcfc57fb92b9a7f6daf6c721f074b72`；hop `2`；状态 `ANNOTATED_CO_MENTION_REVIEW`；原文：The Martyrdom of Saint Lawrence is a 1558 painting by Titian, now in the church of I Gesuiti in Venice.
- `3hop1__109196_720914_41132`；文档 `The Martyrdom of Saint Lawrence (Titian)` / `chunk-6bcfc57fb92b9a7f6daf6c721f074b72`；hop `2`；状态 `ANNOTATED_CO_MENTION_REVIEW`；原文：The Martyrdom of Saint Lawrence is a 1558 painting by Titian, now in the church of I Gesuiti in Venice.

## 4. musique / laos — borders → myanmar

关系ID `R_d1bca0a61acd12523f55`；QA 25；来源组件 1；路径签名 25；起始实体 25；跳数 [2]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop3__175072_88460_30152_20999", "4hop3__220945_88460_30152_20999", "4hop3__238811_88460_30152_20999", "4hop3__257340_88460_30152_20999", "4hop3__270458_88460_30152_20999", "4hop3__279362_88460_30152_20999", "4hop3__310746_88460_30152_20999", "4hop3__323121_88460_30152_20999", "4hop3__372437_88460_30152_20999", "4hop3__405277_88460_30152_20999", "4hop3__426860_88460_30152_20999", "4hop3__439878_88460_30152_20999", "4hop3__474028_88460_30152_20999", "4hop3__507819_88460_30152_20999", "4hop3__519729_88460_30152_20999", "4hop3__547073_88460_30152_20999", "4hop3__577443_88460_30152_20999", "4hop3__630723_88460_30152_20999", "4hop3__638064_88460_30152_20999", "4hop3__650050_88460_30152_20999", "4hop3__700962_88460_30152_20999", "4hop3__746868_88460_30152_20999", "4hop3__754156_88460_30152_20999", "4hop3__839787_88460_30152_20999", "4hop3__860588_88460_30152_20999"]

- `4hop3__257340_88460_30152_20999`；文档 `Geography of Myanmar` / `chunk-4436d54a3418675134d487432ff09497`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Myanmar (also known as Burma) is the northwestern-most country of mainland Southeast Asia, bordering China, India, Bangladesh, Thailand and Laos.
- `4hop3__650050_88460_30152_20999`；文档 `Geography of Myanmar` / `chunk-4436d54a3418675134d487432ff09497`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Myanmar (also known as Burma) is the northwestern-most country of mainland Southeast Asia, bordering China, India, Bangladesh, Thailand and Laos.
- `4hop3__754156_88460_30152_20999`；文档 `Geography of Myanmar` / `chunk-4436d54a3418675134d487432ff09497`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Myanmar (also known as Burma) is the northwestern-most country of mainland Southeast Asia, bordering China, India, Bangladesh, Thailand and Laos.

## 5. musique / east timor — is governed by → francisco guterres

关系ID `R_ed82fbfa1288489a8e58`；QA 25；来源组件 2；路径签名 20；起始实体 20；跳数 [3, 4]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop1__103440_443779_52195", "3hop1__103662_443779_52195", "3hop1__103881_443779_52195", "3hop1__105126_443779_52195", "3hop1__105767_443779_52195", "3hop1__106094_443779_52195", "3hop1__106313_443779_52195", "3hop1__106900_443779_52195", "3hop1__144439_443779_52195", "3hop1__144678_443779_52195", "3hop1__145212_443779_52195", "3hop1__145290_443779_52195", "3hop1__145411_443779_52195", "3hop1__163024_443779_52195", "3hop1__222380_443779_52195", "3hop1__275261_443779_52195", "3hop1__438364_443779_52195", "3hop1__487301_443779_52195", "3hop1__488744_443779_52195", "3hop1__489567_443779_52195", "3hop1__504362_443779_52195", "3hop1__604797_443779_52195", "3hop1__743797_443779_52195", "3hop1__749581_443779_52195", "4hop1__93963_170667_443779_52195"]

- `3hop1__145290_443779_52195`；文档 `East Timor` / `chunk-66feb1de439ac0f84fc4595224a3c68a`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：1% other religions Demonym East Timorese Timorese Maubere (informal) Government Unitary semi-presidential constitutional republic President Francisco Guterres Prime Minister Mari Alkatiri Legislature National Parliament Formation Portuguese Timor 16th century Independence declared 28 November 1975 Annexation by Indones
- `3hop1__105767_443779_52195`；文档 `East Timor` / `chunk-66feb1de439ac0f84fc4595224a3c68a`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：1% other religions Demonym East Timorese Timorese Maubere (informal) Government Unitary semi-presidential constitutional republic President Francisco Guterres Prime Minister Mari Alkatiri Legislature National Parliament Formation Portuguese Timor 16th century Independence declared 28 November 1975 Annexation by Indones
- `3hop1__105126_443779_52195`；文档 `East Timor` / `chunk-66feb1de439ac0f84fc4595224a3c68a`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：1% other religions Demonym East Timorese Timorese Maubere (informal) Government Unitary semi-presidential constitutional republic President Francisco Guterres Prime Minister Mari Alkatiri Legislature National Parliament Formation Portuguese Timor 16th century Independence declared 28 November 1975 Annexation by Indones

## 6. musique / charles mingus — was born in → arizona

关系ID `R_a77ac8022a8a447b37b8`；QA 24；来源组件 4；路径签名 22；起始实体 11；跳数 [2]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop1__236903_153080_159767_81096", "4hop1__236903_153080_33897_81096", "4hop1__310029_153080_159767_81096", "4hop1__310029_153080_33897_81096", "4hop1__708184_153080_159767_81096", "4hop1__708184_153080_33897_81096", "4hop1__720201_153080_159767_81096", "4hop1__726152_153080_159767_81096", "4hop1__726152_153080_33897_81096", "4hop1__726391_153080_159767_81096", "4hop1__726391_153080_33897_81096", "4hop1__726391_153080_33952_33939", "4hop1__726391_153080_33952_34053", "4hop1__726391_153080_33952_34109", "4hop1__752321_153080_159767_81096", "4hop1__752321_153080_33897_81096", "4hop1__802394_153080_159767_81096", "4hop1__802394_153080_33897_81096", "4hop1__813171_153080_159767_81096", "4hop1__813171_153080_33897_81096", "4hop1__842143_153080_159767_81096", "4hop1__842143_153080_33897_81096", "4hop1__846600_153080_159767_81096", "4hop1__846600_153080_33897_81096"]

- `4hop1__726391_153080_33952_33939`；文档 `Charles Mingus` / `chunk-78134c6460fdbbbec357c8a7ba6e2e5e`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Charles Mingus was born in Nogales, Arizona.
- `4hop1__726391_153080_33952_34109`；文档 `Charles Mingus` / `chunk-78134c6460fdbbbec357c8a7ba6e2e5e`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Charles Mingus was born in Nogales, Arizona.
- `4hop1__726391_153080_33952_34053`；文档 `Charles Mingus` / `chunk-78134c6460fdbbbec357c8a7ba6e2e5e`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Charles Mingus was born in Nogales, Arizona.

## 7. musique / warner bros. records — is owned by → warner music group

关系ID `R_2df5ec12c867ef69ec9e`；QA 23；来源组件 3；路径签名 22；起始实体 22；跳数 [3]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop1__142044_538202_84283", "3hop1__198276_709625_84283", "3hop1__226638_538202_84283", "3hop1__285585_538202_84283", "3hop1__287291_375759_84283", "3hop1__326941_366209_84283", "3hop1__389761_567566_84283", "3hop1__390489_502967_84283", "3hop1__45612_502967_84283", "3hop1__459153_544076_84283", "3hop1__462125_538202_84283", "3hop1__480375_709625_84283", "3hop1__511157_709625_84283", "3hop1__518381_709625_84283", "3hop1__529164_567566_84283", "3hop1__568951_567566_84283", "3hop1__63037_567566_84283", "3hop1__66872_709625_84283", "3hop1__71549_486583_84283", "3hop1__742780_567566_84283", "3hop1__829944_474097_84283", "3hop1__830700_538202_84283", "3hop1__84887_538202_84283"]

- `3hop1__71549_486583_84283`；文档 `Warner Records` / `chunk-e905579048a1eb7fa463cf0705490583`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Warner Bros. Records Parent company Warner Music Group Founded March 19, 1958; 60 years ago (1958 - 03 - 19) Founder James Conkling Di
- `3hop1__66872_709625_84283`；文档 `Warner Records` / `chunk-e905579048a1eb7fa463cf0705490583`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Warner Bros. Records Parent company Warner Music Group Founded March 19, 1958; 60 years ago (1958 - 03 - 19) Founder James Conkling Di
- `3hop1__45612_502967_84283`；文档 `Warner Records` / `chunk-e905579048a1eb7fa463cf0705490583`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Warner Bros. Records Parent company Warner Music Group Founded March 19, 1958; 60 years ago (1958 - 03 - 19) Founder James Conkling Di

## 8. 2wiki / george gershwin — place of death → hollywood

关系ID `R_c221e1219d89febe1e17`；QA 22；来源组件 1；路径签名 22；起始实体 22；跳数 [2]；质量 `L1_SAME_DOC_TEXT_ANCHOR_CANDIDATE`。

QIDs：["0069c0220bde11eba7f7acde48001122", "047992200bdc11eba7f7acde48001122", "161e9e380bde11eba7f7acde48001122", "3ed581120bdd11eba7f7acde48001122", "42e601400bde11eba7f7acde48001122", "6b2264400bda11eba7f7acde48001122", "71d367cc0bde11eba7f7acde48001122", "76876db80bde11eba7f7acde48001122", "82fbc7500bda11eba7f7acde48001122", "8408f6e60bd911eba7f7acde48001122", "9bf1d3960bdd11eba7f7acde48001122", "bd8cb9320bdb11eba7f7acde48001122", "c218f9d20bdd11eba7f7acde48001122", "c4ec341c0bdd11eba7f7acde48001122", "cd4ceac40bd911eba7f7acde48001122", "d20fdacc0bdd11eba7f7acde48001122", "de6a45640bdd11eba7f7acde48001122", "dffcad440bd911eba7f7acde48001122", "e0011d020bd911eba7f7acde48001122", "ec493e4a0bda11eba7f7acde48001122", "fc9b8ec00bd911eba7f7acde48001122", "fdc90af60bda11eba7f7acde48001122"]

- `047992200bdc11eba7f7acde48001122`；文档 `George Gershwin` / `chunk-d80469e06433032e21b6442d691d94c1`；hop `2`；状态 `ANNOTATED_BOTH_ENDPOINT_MENTIONS`；原文：Gershwin moved to Hollywood and composed numerous film scores.
- `bd8cb9320bdb11eba7f7acde48001122`；文档 `George Gershwin` / `chunk-d80469e06433032e21b6442d691d94c1`；hop `2`；状态 `ANNOTATED_BOTH_ENDPOINT_MENTIONS`；原文：Gershwin moved to Hollywood and composed numerous film scores.
- `de6a45640bdd11eba7f7acde48001122`；文档 `George Gershwin` / `chunk-d80469e06433032e21b6442d691d94c1`；hop `2`；状态 `ANNOTATED_BOTH_ENDPOINT_MENTIONS`；原文：Gershwin moved to Hollywood and composed numerous film scores.

## 9. musique / 1894–95 fa cup — winner → aston villa

关系ID `R_455e23ea4de431961cc9`；QA 22；来源组件 1；路径签名 22；起始实体 1；跳数 [1]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop2__304722_203717_63959", "3hop2__304722_230978_63959", "3hop2__304722_238553_63959", "3hop2__304722_297619_63959", "3hop2__304722_330033_63959", "3hop2__304722_372858_63959", "3hop2__304722_397371_63959", "3hop2__304722_398767_63959", "3hop2__304722_423353_63959", "3hop2__304722_466316_63959", "3hop2__304722_526346_63959", "3hop2__304722_582839_63959", "3hop2__304722_590317_63959", "3hop2__304722_591230_63959", "3hop2__304722_602987_63959", "3hop2__304722_667199_63959", "3hop2__304722_689786_63959", "3hop2__304722_692815_63959", "3hop2__304722_740784_63959", "3hop2__304722_747004_63959", "3hop2__304722_781203_63959", "3hop2__304722_796034_63959"]

- `3hop2__304722_397371_63959`；文档 `1894–95 FA Cup` / `chunk-b6adc29474b3a6407e33fde255705405`；hop `1`；状态 `ANSWER_ONLY_REVIEW`；原文：owing morning, along with cash from a drawer. The cup was replaced by a copy of the original, made by Howard Vaughton, the former Aston Villa player and England international, who had opened a silversmith's business after his retirement from the game.
- `3hop2__304722_590317_63959`；文档 `1894–95 FA Cup` / `chunk-b6adc29474b3a6407e33fde255705405`；hop `1`；状态 `ANSWER_ONLY_REVIEW`；原文：owing morning, along with cash from a drawer. The cup was replaced by a copy of the original, made by Howard Vaughton, the former Aston Villa player and England international, who had opened a silversmith's business after his retirement from the game.
- `3hop2__304722_747004_63959`；文档 `1894–95 FA Cup` / `chunk-b6adc29474b3a6407e33fde255705405`；hop `1`；状态 `ANSWER_ONLY_REVIEW`；原文：owing morning, along with cash from a drawer. The cup was replaced by a copy of the original, made by Howard Vaughton, the former Aston Villa player and England international, who had opened a silversmith's business after his retirement from the game.

## 10. musique / toronto — is located in → casa loma

关系ID `R_b9b543ff1eb738068228`；QA 22；来源组件 1；路径签名 22；起始实体 22；跳数 [3]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop1__210639_147339_51423", "3hop1__241001_568433_51423", "3hop1__254856_400692_51423", "3hop1__274148_792411_51423", "3hop1__305566_568433_51423", "3hop1__307152_400692_51423", "3hop1__337705_132457_51423", "3hop1__389069_132457_51423", "3hop1__389955_132457_51423", "3hop1__401538_132457_51423", "3hop1__408237_400692_51423", "3hop1__458916_665330_51423", "3hop1__506062_792411_51423", "3hop1__540585_568433_51423", "3hop1__572324_568433_51423", "3hop1__602329_792411_51423", "3hop1__671542_665330_51423", "3hop1__699507_792411_51423", "3hop1__702699_792411_51423", "3hop1__715607_792411_51423", "3hop1__726561_132457_51423", "3hop1__862117_792411_51423"]

- `3hop1__210639_147339_51423`；文档 `Casa Loma` / `chunk-1846ee1b0bca3b347101585cd1c18565`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Casa Loma (Spanish for ``Hill House '') is a Gothic Revival style mansion and garden in midtown Toronto, Ontario, Canada, that is now a historic house museum and landmark.
- `3hop1__401538_132457_51423`；文档 `Casa Loma` / `chunk-1846ee1b0bca3b347101585cd1c18565`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Casa Loma (Spanish for ``Hill House '') is a Gothic Revival style mansion and garden in midtown Toronto, Ontario, Canada, that is now a historic house museum and landmark.
- `3hop1__389069_132457_51423`；文档 `Casa Loma` / `chunk-1846ee1b0bca3b347101585cd1c18565`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文：Casa Loma (Spanish for ``Hill House '') is a Gothic Revival style mansion and garden in midtown Toronto, Ontario, Canada, that is now a historic house museum and landmark.

## 11. musique / pima county — contains administrative territorial entity → tucson

关系ID `R_00676cd0dfb96126bea5`；QA 21；来源组件 5；路径签名 9；起始实体 5；跳数 [2]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop1__273571_834494_33939", "3hop1__273571_834494_34053", "3hop1__273571_834494_34088", "3hop1__273571_834494_34099", "3hop1__273571_834494_34109", "3hop1__354480_834494_33939", "3hop1__354480_834494_34053", "3hop1__354480_834494_34088", "3hop1__354480_834494_34099", "3hop1__354480_834494_34109", "3hop1__516535_834494_33939", "3hop1__516535_834494_34053", "3hop1__516535_834494_34088", "3hop1__516535_834494_34099", "3hop1__516535_834494_34109", "3hop1__639955_834494_33939", "3hop1__639955_834494_34053", "3hop1__639955_834494_34088", "3hop1__639955_834494_34099", "3hop1__639955_834494_34109", "3hop1__764280_834494_34053"]

- `3hop1__516535_834494_34053`；文档 `Pima County Natural Resources, Parks and Recreation` / `chunk-e38a6d3341beb2b96edd90c4cde313ad`；hop `2`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- `3hop1__516535_834494_34109`；文档 `Pima County Natural Resources, Parks and Recreation` / `chunk-e38a6d3341beb2b96edd90c4cde313ad`；hop `2`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- `3hop1__639955_834494_33939`；文档 `Pima County Natural Resources, Parks and Recreation` / `chunk-e38a6d3341beb2b96edd90c4cde313ad`；hop `2`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.

## 12. musique / yaxing coach — headquarters location → yangzhou

关系ID `R_0a5cbb8247e5e94e3f88`；QA 21；来源组件 3；路径签名 12；起始实体 3；跳数 [1, 2, 3]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop2__326964_263934_7713", "3hop2__326964_265410_7713", "3hop2__326964_320101_7713", "3hop2__326964_36852_7713", "3hop2__326964_464925_7713", "3hop2__326964_573858_7713", "3hop2__326964_734214_7713", "3hop2__326964_7707_7713", "3hop2__326964_7719_7713", "3hop2__326964_7721_7713", "3hop2__326964_7845_7713", "3hop2__326964_7855_7713", "3hop2__326964_7861_7713", "3hop2__326964_789654_7713", "3hop2__326964_811351_7713", "3hop2__326964_846_7713", "3hop2__326964_851134_7713", "3hop2__36852_326964_7713", "3hop2__573858_326964_7713", "4hop3__857_846_326964_7713", "4hop3__862_846_326964_7713"]

- `3hop2__326964_7861_7713`；文档 `Yaxing Coach` / `chunk-324ce9dc939981327bf23d7485598c32`；hop `1`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Yaxing Coach (Yangzhou Yaxing Motor Coach Co.
- `3hop2__326964_7719_7713`；文档 `Yaxing Coach` / `chunk-324ce9dc939981327bf23d7485598c32`；hop `1`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Yaxing Coach (Yangzhou Yaxing Motor Coach Co.
- `3hop2__326964_846_7713`；文档 `Yaxing Coach` / `chunk-324ce9dc939981327bf23d7485598c32`；hop `1`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Yaxing Coach (Yangzhou Yaxing Motor Coach Co.

## 13. musique / brown county — capital → green bay

关系ID `R_117ad33db9018fcb8ba2`；QA 21；来源组件 1；路径签名 21；起始实体 12；跳数 [4]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop1__199362_378185_282674_759393", "4hop1__199362_765799_282674_759393", "4hop1__199881_378185_282674_759393", "4hop1__199881_765799_282674_759393", "4hop1__324759_378185_282674_759393", "4hop1__324759_765799_282674_759393", "4hop1__344155_378185_282674_759393", "4hop1__344155_765799_282674_759393", "4hop1__399219_765799_282674_759393", "4hop1__436202_378185_282674_759393", "4hop1__436202_765799_282674_759393", "4hop1__638706_378185_282674_759393", "4hop1__638706_765799_282674_759393", "4hop1__668178_378185_282674_759393", "4hop1__668178_765799_282674_759393", "4hop1__690653_378185_282674_759393", "4hop1__707078_378185_282674_759393", "4hop1__707078_765799_282674_759393", "4hop1__814776_378185_282674_759393", "4hop1__814776_765799_282674_759393", "4hop1__833841_378185_282674_759393"]

- `4hop1__638706_765799_282674_759393`；文档 `Jerome Quinn` / `chunk-c5fa81d7f6b9b3314bac78932413731a`；hop `4`；状态 `ANNOTATED_CO_MENTION_REVIEW`；原文：Born in Green Bay, Wisconsin, Quinn was a realtor and served on the Green Bay Common Council, the Brown County, Wisconsin Board of Supervisors, the local Board of Education, and the Wisconsin State Assembly from 1955 until 1973.
- `4hop1__199362_765799_282674_759393`；文档 `Jerome Quinn` / `chunk-c5fa81d7f6b9b3314bac78932413731a`；hop `4`；状态 `ANNOTATED_CO_MENTION_REVIEW`；原文：Born in Green Bay, Wisconsin, Quinn was a realtor and served on the Green Bay Common Council, the Brown County, Wisconsin Board of Supervisors, the local Board of Education, and the Wisconsin State Assembly from 1955 until 1973.
- `4hop1__707078_378185_282674_759393`；文档 `Jerome Quinn` / `chunk-c5fa81d7f6b9b3314bac78932413731a`；hop `4`；状态 `ANNOTATED_CO_MENTION_REVIEW`；原文：Born in Green Bay, Wisconsin, Quinn was a realtor and served on the Green Bay Common Council, the Brown County, Wisconsin Board of Supervisors, the local Board of Education, and the Wisconsin State Assembly from 1955 until 1973.

## 14. musique / outagamie county — shares border with → brown county

关系ID `R_410ba88b3309be88dae0`；QA 21；来源组件 1；路径签名 21；起始实体 12；跳数 [3]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop1__199362_378185_282674_759393", "4hop1__199362_765799_282674_759393", "4hop1__199881_378185_282674_759393", "4hop1__199881_765799_282674_759393", "4hop1__324759_378185_282674_759393", "4hop1__324759_765799_282674_759393", "4hop1__344155_378185_282674_759393", "4hop1__344155_765799_282674_759393", "4hop1__399219_765799_282674_759393", "4hop1__436202_378185_282674_759393", "4hop1__436202_765799_282674_759393", "4hop1__638706_378185_282674_759393", "4hop1__638706_765799_282674_759393", "4hop1__668178_378185_282674_759393", "4hop1__668178_765799_282674_759393", "4hop1__690653_378185_282674_759393", "4hop1__707078_378185_282674_759393", "4hop1__707078_765799_282674_759393", "4hop1__814776_378185_282674_759393", "4hop1__814776_765799_282674_759393", "4hop1__833841_378185_282674_759393"]

- `4hop1__638706_765799_282674_759393`；文档 `Pulaski High School` / `chunk-11d07c8b5b1acbf9f2f54809ea8059e6`；hop `3`；状态 `ANSWER_ONLY_REVIEW`；原文：Pulaski High School is a public high school in Pulaski, Wisconsin, in Brown County, Wisconsin (school district also serves parts of Shawano, Outagamie and Oconto counties), that serves students in grades 9 through 12. Its mascot is the Red Raider.
- `4hop1__199362_765799_282674_759393`；文档 `Pulaski High School` / `chunk-11d07c8b5b1acbf9f2f54809ea8059e6`；hop `3`；状态 `ANSWER_ONLY_REVIEW`；原文：Pulaski High School is a public high school in Pulaski, Wisconsin, in Brown County, Wisconsin (school district also serves parts of Shawano, Outagamie and Oconto counties), that serves students in grades 9 through 12. Its mascot is the Red Raider.
- `4hop1__707078_378185_282674_759393`；文档 `Pulaski High School` / `chunk-11d07c8b5b1acbf9f2f54809ea8059e6`；hop `3`；状态 `ANSWER_ONLY_REVIEW`；原文：Pulaski High School is a public high school in Pulaski, Wisconsin, in Brown County, Wisconsin (school district also serves parts of Shawano, Outagamie and Oconto counties), that serves students in grades 9 through 12. Its mascot is the Red Raider.

## 15. musique / columbia — shares border with → forest acres

关系ID `R_772b1737ee8393490691`；QA 20；来源组件 1；路径签名 16；起始实体 16；跳数 [3]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop1__129721_32392_823060_610794", "4hop1__130508_32392_823060_610794", "4hop1__130623_32392_823060_610794", "4hop1__131611_32392_823060_610794", "4hop1__131632_32392_823060_610794", "4hop1__13170_32392_823060_610794", "4hop1__145087_32392_823060_610794", "4hop1__161605_32392_823060_610794", "4hop1__37608_32392_823060_610794", "4hop1__408432_32392_823060_610794", "4hop1__429751_32392_823060_610794", "4hop1__433767_32392_823060_610794", "4hop1__44149_32392_823060_610794", "4hop1__444892_32392_823060_610794", "4hop1__56226_32392_823060_610794", "4hop1__73810_32392_823060_610794", "4hop1__777217_32392_823060_610794", "4hop1__788226_32392_823060_610794", "4hop1__819901_32392_823060_610794", "4hop1__89632_32392_823060_610794"]

- `4hop1__131611_32392_823060_610794`；文档 `WWNQ` / `chunk-30725f6778471830474e6b2867b6a31b`；hop `3`；状态 `ANNOTATED_CO_MENTION_REVIEW`；原文：WWNQ is a radio station licensed to Forest Acres, South Carolina, serving the Columbia, South Carolina market.
- `4hop1__161605_32392_823060_610794`；文档 `WWNQ` / `chunk-30725f6778471830474e6b2867b6a31b`；hop `3`；状态 `ANNOTATED_CO_MENTION_REVIEW`；原文：WWNQ is a radio station licensed to Forest Acres, South Carolina, serving the Columbia, South Carolina market.
- `4hop1__130623_32392_823060_610794`；文档 `WWNQ` / `chunk-30725f6778471830474e6b2867b6a31b`；hop `3`；状态 `ANNOTATED_CO_MENTION_REVIEW`；原文：WWNQ is a radio station licensed to Forest Acres, South Carolina, serving the Columbia, South Carolina market.

## 16. musique / forest acres — located in the administrative territorial entity → richland county

关系ID `R_fdbb628adbef1dc4c063`；QA 20；来源组件 1；路径签名 16；起始实体 16；跳数 [4]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop1__129721_32392_823060_610794", "4hop1__130508_32392_823060_610794", "4hop1__130623_32392_823060_610794", "4hop1__131611_32392_823060_610794", "4hop1__131632_32392_823060_610794", "4hop1__13170_32392_823060_610794", "4hop1__145087_32392_823060_610794", "4hop1__161605_32392_823060_610794", "4hop1__37608_32392_823060_610794", "4hop1__408432_32392_823060_610794", "4hop1__429751_32392_823060_610794", "4hop1__433767_32392_823060_610794", "4hop1__44149_32392_823060_610794", "4hop1__444892_32392_823060_610794", "4hop1__56226_32392_823060_610794", "4hop1__73810_32392_823060_610794", "4hop1__777217_32392_823060_610794", "4hop1__788226_32392_823060_610794", "4hop1__819901_32392_823060_610794", "4hop1__89632_32392_823060_610794"]

- `4hop1__131611_32392_823060_610794`；文档 `Forest Acres, South Carolina` / `chunk-2b12b45c61a67b417d9b3f3eff1b8539`；hop `4`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Forest Acres is a city in Richland County, South Carolina, United States.
- `4hop1__161605_32392_823060_610794`；文档 `Forest Acres, South Carolina` / `chunk-2b12b45c61a67b417d9b3f3eff1b8539`；hop `4`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Forest Acres is a city in Richland County, South Carolina, United States.
- `4hop1__130623_32392_823060_610794`；文档 `Forest Acres, South Carolina` / `chunk-2b12b45c61a67b417d9b3f3eff1b8539`；hop `4`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Forest Acres is a city in Richland County, South Carolina, United States.

## 17. musique / kingdom of saudi arabia — founded in → 1932

关系ID `R_7f7bb69b042bc60c7e79`；QA 19；来源组件 1；路径签名 17；起始实体 10；跳数 [4]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop1__105002_17130_70784_61381", "4hop1__105401_17130_70784_61381", "4hop1__105688_17130_70784_61381", "4hop1__17192_17130_70784_61381", "4hop1__343844_17130_70784_61381", "4hop1__443274_17130_70784_61381", "4hop1__638988_17130_70784_61381", "4hop2__71753_158279_70784_61381", "4hop2__71753_158985_70784_61381", "4hop2__71753_261673_70784_61381", "4hop2__71753_623626_70784_61381", "4hop2__71753_648517_70784_61381", "4hop2__71753_685934_70784_61381", "4hop2__71753_729371_70784_61381", "4hop2__9988_158279_70784_61381", "4hop2__9988_158985_70784_61381", "4hop2__9988_261673_70784_61381", "4hop2__9988_685934_70784_61381", "4hop2__9988_729371_70784_61381"]

- `4hop2__71753_648517_70784_61381`；文档 `Saudi Arabia` / `chunk-0168e4dadfe77f395f20ee25f97c2adc`；hop `4`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： The Kingdom of Saudi Arabia was founded in 1932 by Ibn Saud.
- `4hop2__9988_261673_70784_61381`；文档 `Saudi Arabia` / `chunk-0168e4dadfe77f395f20ee25f97c2adc`；hop `4`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： The Kingdom of Saudi Arabia was founded in 1932 by Ibn Saud.
- `4hop2__71753_729371_70784_61381`；文档 `Saudi Arabia` / `chunk-0168e4dadfe77f395f20ee25f97c2adc`；hop `4`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： The Kingdom of Saudi Arabia was founded in 1932 by Ibn Saud.

## 18. musique / universal music group. — headquarters location → santa monica

关系ID `R_896a04773886be6a8a38`；QA 18；来源组件 4；路径签名 10；起始实体 5；跳数 [3]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop1__151650_5274_458768_33632", "4hop1__151650_5274_458768_33633", "4hop1__151650_5274_458768_33637", "4hop1__151650_5274_458768_33677", "4hop1__151903_5274_458768_33633", "4hop1__151903_5274_458768_33637", "4hop1__151903_5274_458768_33677", "4hop1__152146_5274_458768_33632", "4hop1__152146_5274_458768_33633", "4hop1__152146_5274_458768_33637", "4hop1__152146_5274_458768_33677", "4hop1__152562_5274_458768_33632", "4hop1__152562_5274_458768_33633", "4hop1__152562_5274_458768_33637", "4hop1__152562_5274_458768_33677", "4hop1__3496_5274_458768_33633", "4hop1__3496_5274_458768_33637", "4hop1__3496_5274_458768_33677"]

- `4hop1__152146_5274_458768_33632`；文档 `The Right Stuff Records` / `chunk-3511c179f35f2b35956471d5e42da1c7`；hop `3`；状态 `ANSWER_ONLY_REVIEW`；原文：ght Stuff Records is a reissue record label that was part of EMI, which is now owned by Universal Music Group and is based out of Santa Monica, California.
- `4hop1__151650_5274_458768_33633`；文档 `The Right Stuff Records` / `chunk-3511c179f35f2b35956471d5e42da1c7`；hop `3`；状态 `ANSWER_ONLY_REVIEW`；原文：ght Stuff Records is a reissue record label that was part of EMI, which is now owned by Universal Music Group and is based out of Santa Monica, California.
- `4hop1__152562_5274_458768_33633`；文档 `The Right Stuff Records` / `chunk-3511c179f35f2b35956471d5e42da1c7`；hop `3`；状态 `ANSWER_ONLY_REVIEW`；原文：ght Stuff Records is a reissue record label that was part of EMI, which is now owned by Universal Music Group and is based out of Santa Monica, California.

## 19. musique / martin luther — preached a sermon at → wittenberg

关系ID `R_b8d4c764b67bccc5a355`；QA 18；来源组件 1；路径签名 18；起始实体 18；跳数 [3]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop1__163763_49925_13759_736921", "4hop1__166471_49925_13759_736921", "4hop1__228808_49925_13759_736921", "4hop1__264443_49925_13759_736921", "4hop1__277409_49925_13759_736921", "4hop1__341156_49925_13759_736921", "4hop1__391525_49925_13759_736921", "4hop1__562740_49925_13759_736921", "4hop1__56635_49925_13759_736921", "4hop1__570103_49925_13759_736921", "4hop1__571599_49925_13759_736921", "4hop1__580153_49925_13759_736921", "4hop1__629520_49925_13759_736921", "4hop1__636860_49925_13759_736921", "4hop1__696484_49925_13759_736921", "4hop1__711307_49925_13759_736921", "4hop1__749363_49925_13759_736921", "4hop1__836115_49925_13759_736921"]

- `4hop1__228808_49925_13759_736921`；文档 `Mary, mother of Jesus` / `chunk-d6ec11eba2f0c44378eba30ba5a93e78`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： other departed saints to be idolatry. His final thoughts on Marian devotion and veneration are preserved in a sermon preached at Wittenberg only a month before his death:
- `4hop1__571599_49925_13759_736921`；文档 `Mary, mother of Jesus` / `chunk-d6ec11eba2f0c44378eba30ba5a93e78`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： other departed saints to be idolatry. His final thoughts on Marian devotion and veneration are preserved in a sermon preached at Wittenberg only a month before his death:
- `4hop1__56635_49925_13759_736921`；文档 `Mary, mother of Jesus` / `chunk-d6ec11eba2f0c44378eba30ba5a93e78`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： other departed saints to be idolatry. His final thoughts on Marian devotion and veneration are preserved in a sermon preached at Wittenberg only a month before his death:

## 20. musique / wittenberg — located in the administrative territorial entity → saxony-anhalt

关系ID `R_c8e00a0d28b686c096ff`；QA 18；来源组件 1；路径签名 18；起始实体 18；跳数 [4]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop1__163763_49925_13759_736921", "4hop1__166471_49925_13759_736921", "4hop1__228808_49925_13759_736921", "4hop1__264443_49925_13759_736921", "4hop1__277409_49925_13759_736921", "4hop1__341156_49925_13759_736921", "4hop1__391525_49925_13759_736921", "4hop1__562740_49925_13759_736921", "4hop1__56635_49925_13759_736921", "4hop1__570103_49925_13759_736921", "4hop1__571599_49925_13759_736921", "4hop1__580153_49925_13759_736921", "4hop1__629520_49925_13759_736921", "4hop1__636860_49925_13759_736921", "4hop1__696484_49925_13759_736921", "4hop1__711307_49925_13759_736921", "4hop1__749363_49925_13759_736921", "4hop1__836115_49925_13759_736921"]

- `4hop1__228808_49925_13759_736921`；文档 `Wittenberg (district)` / `chunk-90f99f1f1a384991663e2c9ac6d3a799`；hop `4`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Wittenberg is a district () in the east of Saxony-Anhalt, Germany.
- `4hop1__571599_49925_13759_736921`；文档 `Wittenberg (district)` / `chunk-90f99f1f1a384991663e2c9ac6d3a799`；hop `4`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Wittenberg is a district () in the east of Saxony-Anhalt, Germany.
- `4hop1__56635_49925_13759_736921`；文档 `Wittenberg (district)` / `chunk-90f99f1f1a384991663e2c9ac6d3a799`；hop `4`；状态 `OPENIE_ENDPOINTS_ONLY_REVIEW`；原文：Wittenberg is a district () in the east of Saxony-Anhalt, Germany.

## 21. musique / kingdom of saudi arabia — was established in → 1930

关系ID `R_dbf00933d90ad66c38c7`；QA 18；来源组件 1；路径签名 17；起始实体 9；跳数 [4]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["4hop1__105401_17130_70784_79935", "4hop1__105688_17130_70784_79935", "4hop1__17192_17130_70784_79935", "4hop1__343844_17130_70784_79935", "4hop1__443274_17130_70784_79935", "4hop1__638988_17130_70784_79935", "4hop2__71753_158279_70784_79935", "4hop2__71753_158985_70784_79935", "4hop2__71753_261673_70784_79935", "4hop2__71753_623626_70784_79935", "4hop2__71753_648517_70784_79935", "4hop2__71753_685934_70784_79935", "4hop2__71753_729371_70784_79935", "4hop2__71753_73205_70784_79935", "4hop2__9988_158279_70784_79935", "4hop2__9988_158985_70784_79935", "4hop2__9988_261673_70784_79935", "4hop2__9988_729371_70784_79935"]

- `4hop2__71753_158279_70784_79935`；文档 `History of Saudi Arabia` / `chunk-024f711b31c84f2488b3629975d4a15f`；hop `4`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： However, between 1902 and 1927, the Al Saud leader, Abdulaziz, carried out a series of wars of conquest which resulted in his establishing the Kingdom of Saudi Arabia in 1930.
- `4hop2__71753_158985_70784_79935`；文档 `History of Saudi Arabia` / `chunk-024f711b31c84f2488b3629975d4a15f`；hop `4`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： However, between 1902 and 1927, the Al Saud leader, Abdulaziz, carried out a series of wars of conquest which resulted in his establishing the Kingdom of Saudi Arabia in 1930.
- `4hop2__9988_158279_70784_79935`；文档 `History of Saudi Arabia` / `chunk-024f711b31c84f2488b3629975d4a15f`；hop `4`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： However, between 1902 and 1927, the Al Saud leader, Abdulaziz, carried out a series of wars of conquest which resulted in his establishing the Kingdom of Saudi Arabia in 1930.

## 22. musique / acura legend — is manufactured by → honda

关系ID `R_b5646f8709f88b47389d`；QA 17；来源组件 2；路径签名 11；起始实体 2；跳数 [1, 2]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop2__132957_132798_40768", "3hop2__132957_132967_40768", "3hop2__132957_132968_40768", "3hop2__132957_133264_40768", "3hop2__132957_133292_40768", "3hop2__132957_222979_40768", "3hop2__132957_295815_40768", "3hop2__132957_379231_40768", "3hop2__132957_433432_40768", "3hop2__132957_483843_40768", "3hop2__132957_51933_40768", "3hop2__132957_52222_40768", "3hop2__132957_593597_40768", "3hop2__132957_595371_40768", "3hop2__132957_76377_40768", "3hop2__132957_800948_40768", "3hop2__222979_132957_40768"]

- `3hop2__132957_222979_40768`；文档 `Acura Legend` / `chunk-69181f112a25ba5e9c1c5e6494fda801`；hop `1`；状态 `OPENIE_QUESTION_CANDIDATE_REVIEW`；原文：The Acura Legend is a mid-size luxury/executive car manufactured by Honda.
- `3hop2__132957_483843_40768`；文档 `Acura Legend` / `chunk-69181f112a25ba5e9c1c5e6494fda801`；hop `1`；状态 `OPENIE_QUESTION_CANDIDATE_REVIEW`；原文：The Acura Legend is a mid-size luxury/executive car manufactured by Honda.
- `3hop2__132957_800948_40768`；文档 `Acura Legend` / `chunk-69181f112a25ba5e9c1c5e6494fda801`；hop `1`；状态 `OPENIE_QUESTION_CANDIDATE_REVIEW`；原文：The Acura Legend is a mid-size luxury/executive car manufactured by Honda.

## 23. musique / toyota — established → lexus

关系ID `R_01b716f9ec8cbc96bda4`；QA 16；来源组件 1；路径签名 9；起始实体 8；跳数 [2]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop1__132795_40769_64047", "3hop1__132798_40769_64047", "3hop1__132967_40769_64047", "3hop1__132968_40769_64047", "3hop1__133264_40769_64047", "3hop1__133292_40769_64047", "3hop1__222979_40769_64047", "3hop1__295815_40769_64047", "3hop1__379231_40769_64047", "3hop1__483843_40769_64047", "3hop1__51933_40769_64047", "3hop1__52222_40769_64047", "3hop1__593597_40769_64047", "3hop1__595371_40769_64047", "3hop1__76377_40769_64047", "3hop1__800948_40769_64047"]

- `3hop1__132795_40769_64047`；文档 `1973 oil crisis` / `chunk-6598bb3bc1d93f577f8058e81c406bb3`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： A decade after the 1973 oil crisis, Honda, Toyota and Nissan, affected by the 1981 voluntary export restraints, opened US assembly plants and established their luxury divisions (Acura, Lexus and Infiniti, respectively) to distinguish themselves from their mass-market brands.
- `3hop1__593597_40769_64047`；文档 `1973 oil crisis` / `chunk-6598bb3bc1d93f577f8058e81c406bb3`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： A decade after the 1973 oil crisis, Honda, Toyota and Nissan, affected by the 1981 voluntary export restraints, opened US assembly plants and established their luxury divisions (Acura, Lexus and Infiniti, respectively) to distinguish themselves from their mass-market brands.
- `3hop1__132968_40769_64047`；文档 `1973 oil crisis` / `chunk-6598bb3bc1d93f577f8058e81c406bb3`；hop `2`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： A decade after the 1973 oil crisis, Honda, Toyota and Nissan, affected by the 1981 voluntary export restraints, opened US assembly plants and established their luxury divisions (Acura, Lexus and Infiniti, respectively) to distinguish themselves from their mass-market brands.

## 24. musique / toronto — is in → toronto coach terminal

关系ID `R_0eaf5feb77cb85413c2d`；QA 16；来源组件 2；路径签名 16；起始实体 14；跳数 [2, 3]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["2hop__128945_47686", "3hop1__210639_147339_47686", "3hop1__241001_568433_47686", "3hop1__305566_568433_47686", "3hop1__337705_132457_47686", "3hop1__389069_132457_47686", "3hop1__389955_132457_47686", "3hop1__401538_132457_47686", "3hop1__458916_651917_47686", "3hop1__458916_665330_47686", "3hop1__540585_568433_47686", "3hop1__572324_568433_47686", "3hop1__671542_651917_47686", "3hop1__671542_665330_47686", "3hop1__726561_132457_47686", "3hop1__83970_685536_47686"]

- `3hop1__389955_132457_47686`；文档 `Toronto Coach Terminal` / `chunk-75a00eb3b8412cba6419b0734ae6463a`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： The terminal is owned by Toronto Coach Terminal Inc.
- `3hop1__83970_685536_47686`；文档 `Toronto Coach Terminal` / `chunk-75a00eb3b8412cba6419b0734ae6463a`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： The terminal is owned by Toronto Coach Terminal Inc.
- `3hop1__389069_132457_47686`；文档 `Toronto Coach Terminal` / `chunk-75a00eb3b8412cba6419b0734ae6463a`；hop `3`；状态 `OPENIE_BRIDGE_CANDIDATE_REVIEW`；原文： The terminal is owned by Toronto Coach Terminal Inc.

## 25. musique / israel — is located in → middle east,

关系ID `R_d8247fe7010c5b6e0bba`；QA 16；来源组件 3；路径签名 16；起始实体 2；跳数 [1, 2]；质量 `L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW`。

QIDs：["3hop2__158279_71753_70784", "4hop2__71753_158279_70784_61381", "4hop2__71753_158279_70784_79935", "4hop2__71753_158985_70784_61381", "4hop2__71753_158985_70784_79935", "4hop2__71753_261673_70784_61381", "4hop2__71753_261673_70784_79935", "4hop2__71753_623626_70784_61381", "4hop2__71753_623626_70784_79935", "4hop2__71753_648517_70784_61381", "4hop2__71753_648517_70784_79935", "4hop2__71753_685934_70784_61381", "4hop2__71753_685934_70784_79935", "4hop2__71753_729371_70784_61381", "4hop2__71753_729371_70784_79935", "4hop2__71753_73205_70784_79935"]

- `4hop2__71753_158279_70784_79935`；文档 `Israel` / `chunk-4cdeecb4685ac7aa24b170b94d5ee8a5`；hop `1`；状态 `OPENIE_QUESTION_CANDIDATE_REVIEW`；原文：Israel (/ ˈɪzreɪəl /; Hebrew: יִשְׂרָאֵל ‎, Arabic: إِسْرَائِيل ‎), officially the State of Israel (Hebrew: מְדִינַת יִשְׂרָאֵל ‎, Arabic: دَوْلَة إِسْرَائِيل ‎), is a country in the Middle East, on the southeastern shore of the Mediterranean Sea and the northern shore of the Red Sea.
- `4hop2__71753_158985_70784_79935`；文档 `Israel` / `chunk-4cdeecb4685ac7aa24b170b94d5ee8a5`；hop `1`；状态 `OPENIE_QUESTION_CANDIDATE_REVIEW`；原文：Israel (/ ˈɪzreɪəl /; Hebrew: יִשְׂרָאֵל ‎, Arabic: إِسْرَائِيل ‎), officially the State of Israel (Hebrew: מְדִינַת יִשְׂרָאֵל ‎, Arabic: دَوْلَة إِسْرَائِيل ‎), is a country in the Middle East, on the southeastern shore of the Mediterranean Sea and the northern shore of the Red Sea.
- `4hop2__71753_73205_70784_79935`；文档 `Israel` / `chunk-4cdeecb4685ac7aa24b170b94d5ee8a5`；hop `1`；状态 `OPENIE_QUESTION_CANDIDATE_REVIEW`；原文：Israel (/ ˈɪzreɪəl /; Hebrew: יִשְׂרָאֵל ‎, Arabic: إِسْرَائِيل ‎), officially the State of Israel (Hebrew: מְדִינַת יִשְׂרָאֵל ‎, Arabic: دَوْلَة إِسْرَائِيل ‎), is a country in the Middle East, on the southeastern shore of the Mediterranean Sea and the northern shore of the Red Sea.

