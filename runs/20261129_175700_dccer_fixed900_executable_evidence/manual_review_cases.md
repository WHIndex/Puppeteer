# 固定900题人工语义复核案例

自动检查不等于人工确认。以下案例均为待复核材料。

## 1. HotpotQA / 5a8e8ddd5542995085b3744f

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：How many Northern Ireland counties does Jacob Stockdale's rugby team cover?
- Gold-blind目标：`19`（NUMBER）
- 矛盾：NUMBER_VALUE_TYPE_CONFLICT:Jacob Stockdale|DECLARED_OBJECT_TYPE_VALUE_CONFLICT:['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6', 'Synthetic Item 7', 'Synthetic Item 8', 'Synthetic Item 9', 'Synthetic Item 10', 'Synthetic Item 11', 'Synthetic Item 12', 'Synthetic Item 13', 'Synthetic Item 14', 'Synthetic Item 15', 'Synthetic Item 16', 'Synthetic Item 17', 'Synthetic Item 18', 'Synthetic Item 19']
- 风险：无自动风险
- 无法验证：AGGREGATION_MEMBERS_NOT_ENUMERATED

Direct：

The answer to the question "How many Northern Ireland counties does Jacob Stockdale's rugby team cover?" is 19.

Dependency候选：

FACT[r_main_0]: "Jacob Stockdale" --count--> "['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6', 'Synthetic Item 7', 'Synthetic Item 8', 'Synthetic Item 9', 'Synthetic Item 10', 'Synthetic Item 11', 'Synthetic Item 12', 'Synthetic Item 13', 'Synthetic Item 14', 'Synthetic Item 15', 'Synthetic Item 16', 'Synthetic Item 17', 'Synthetic Item 18', 'Synthetic Item 19']" [subject_type=ENTITY; object_type=NUMBER; direction=FORWARD]. EXEC[agg0]: COUNT(inputs=[["Synthetic Item 1", "Synthetic Item 2", "Synthetic Item 3", "Synthetic Item 4", "Synthetic Item 5", "Synthetic Item 6", "Synthetic Item 7", "Synthetic Item 8", "Synthetic Item 9", "Synthetic Item 10", "Synthetic Item 11", "Synthetic Item 12", "Synthetic Item 13", "Synthetic Item 14", "Synthetic Item 15", "Synthetic Item 16", "Synthetic Item 17", "Synthetic Item 18", "Synthetic Item 19"]]) -> "19". ANSWER: "19" [type=NUMBER].

## 2. HotpotQA / 5a78b0785542990784727737

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：This Republic, established in 1581 and the focus of The Secret Treaty of Dover, contained how many provinces?
- Gold-blind目标：`Juniper Crown`（ENTITY）
- 矛盾：NUMBER_VALUE_TYPE_CONFLICT:Synthetic Entity 838
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "This Republic, established in 1581 and the focus of The Secret Treaty of Dover, contained how many provinces?" is Juniper Crown.

Dependency候选：

FACT[r_b0_0]: "Secret Treaty of Dover" --formed_or_founded--> "Synthetic Entity 593" [subject_type=ENTITY; object_type=ENTITY; direction=FORWARD]. FACT[r_b0_1]: "Synthetic Entity 593" --semantic_reference--> "Synthetic Entity 838" [subject_type=ENTITY; object_type=ENTITY; direction=FORWARD]. FACT[r_b0_2]: "Synthetic Entity 838" --count--> "Juniper Crown" [subject_type=ENTITY; object_type=ENTITY; direction=FORWARD]. ANSWER: "Juniper Crown" [type=ENTITY].

## 3. HotpotQA / 5a791c6d55429907847277bd

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Surinder Sodhi composed the music for special 26, when was it relieced. 
- Gold-blind目标：`Orchid Point`（ENTITY）
- 矛盾：DATE_VALUE_TYPE_CONFLICT:Synthetic Person 495
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "Surinder Sodhi composed the music for special 26, when was it relieced. " is Orchid Point.

Dependency候选：

FACT[r_b0_0]: "Surinder Sodhi" --composed_by--> "Synthetic Person 495" [subject_type=ENTITY; object_type=PERSON; direction=FORWARD]. FACT[r_b0_1]: "Synthetic Person 495" --date--> "Orchid Point" [subject_type=PERSON; object_type=ENTITY; direction=FORWARD]. ANSWER: "Orchid Point" [type=ENTITY].

## 4. HotpotQA / 5ab2de005542991669774114

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Did Amélie Mauresmo and Gabriela Sabatini earn the same number of olympic medals?
- Gold-blind目标：`no`（BOOLEAN）
- 矛盾：NUMBER_VALUE_TYPE_CONFLICT:Did Amélie Mauresmo
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "Did Amélie Mauresmo and Gabriela Sabatini earn the same number of olympic medals?" is no.

Dependency候选：

FACT[r_b0_0]: "Did Amélie Mauresmo" --count--> "False" [subject_type=ENTITY; object_type=BOOLEAN; direction=FORWARD]. FACT[r_b1_0]: "Gabriela Sabatini earn the same number of olympic medals" --count--> "1" [subject_type=ENTITY; object_type=BOOLEAN; direction=FORWARD]. EXEC[cmp0]: EQUAL(inputs=[false, 1]) -> "no". ANSWER: "no" [type=BOOLEAN].

## 5. HotpotQA / 5a89ef875542993b751ca9bc

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：How many hours of community service was the captain of the 54th largest spill in history as of 1989 sentenced to?
- Gold-blind目标：`6`（NUMBER）
- 矛盾：NUMBER_VALUE_TYPE_CONFLICT:54th la|DECLARED_OBJECT_TYPE_VALUE_CONFLICT:['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6']
- 风险：无自动风险
- 无法验证：AGGREGATION_MEMBERS_NOT_ENUMERATED

Direct：

The answer to the question "How many hours of community service was the captain of the 54th largest spill in history as of 1989 sentenced to?" is 6.

Dependency候选：

FACT[r_main_0]: "54th la" --count--> "['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6']" [subject_type=ENTITY; object_type=NUMBER; direction=FORWARD]. EXEC[agg0]: COUNT(inputs=[["Synthetic Item 1", "Synthetic Item 2", "Synthetic Item 3", "Synthetic Item 4", "Synthetic Item 5", "Synthetic Item 6"]]) -> "6". ANSWER: "6" [type=NUMBER].

## 6. HotpotQA / 5ab721385542992aa3b8c7a3

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：David Charles Abell is recognised as an authoritative interpreter of the musicals of a composer that has won how many Tony Awards?
- Gold-blind目标：`Juniper Crown`（ENTITY）
- 矛盾：NUMBER_VALUE_TYPE_CONFLICT:Synthetic Entity 872
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "David Charles Abell is recognised as an authoritative interpreter of the musicals of a composer that has won how many Tony Awards?" is Juniper Crown.

Dependency候选：

FACT[r_b0_0]: "David Charles Abell" --composed_by--> "Synthetic Person 707" [subject_type=ENTITY; object_type=PERSON; direction=FORWARD]. FACT[r_b0_1]: "Synthetic Person 707" --event_result--> "Synthetic Entity 872" [subject_type=PERSON; object_type=ENTITY; direction=FORWARD]. FACT[r_b0_2]: "Synthetic Entity 872" --count--> "Juniper Crown" [subject_type=ENTITY; object_type=ENTITY; direction=FORWARD]. ANSWER: "Juniper Crown" [type=ENTITY].

## 7. HotpotQA / 5a8f5e935542992414482a83

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：What is the population of the borough Burnley High School is in?
- Gold-blind目标：`Orchid Point`（ENTITY）
- 矛盾：NUMERIC_OR_DATE_SUBJECT_FOR_ENTITY_RELATION:5
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "What is the population of the borough Burnley High School is in?" is Orchid Point.

Dependency候选：

FACT[r_b0_0]: "Burnley High School" --population_or_rank--> "5" [subject_type=ENTITY; object_type=NUMBER; direction=FORWARD]. FACT[r_b0_1]: "5" --located_in--> "Orchid Point" [subject_type=NUMBER; object_type=ENTITY; direction=FORWARD]. ANSWER: "Orchid Point" [type=ENTITY].

## 8. HotpotQA / 5abdbc8c5542993f32c2a036

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Tobago Express operated as a sister airline of a state-owned airline that employs more than how many people?
- Gold-blind目标：`Orchid Point`（ENTITY）
- 矛盾：NUMBER_VALUE_TYPE_CONFLICT:Synthetic Person 513
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "Tobago Express operated as a sister airline of a state-owned airline that employs more than how many people?" is Orchid Point.

Dependency候选：

FACT[r_b0_0]: "Tobago Express" --owned_or_led_by--> "Synthetic Person 513" [subject_type=ENTITY; object_type=PERSON; direction=FORWARD]. FACT[r_b0_1]: "Synthetic Person 513" --count--> "Orchid Point" [subject_type=PERSON; object_type=ENTITY; direction=FORWARD]. ANSWER: "Orchid Point" [type=ENTITY].

## 9. MuSiQue / 2hop__85036_3807

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：How many supporters of the country whose capitol is Lhasa were expected in Canberra to protest?
- Gold-blind目标：`16`（NUMBER）
- 矛盾：DECLARED_OBJECT_TYPE_VALUE_CONFLICT:['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6', 'Synthetic Item 7', 'Synthetic Item 8', 'Synthetic Item 9', 'Synthetic Item 10', 'Synthetic Item 11', 'Synthetic Item 12', 'Synthetic Item 13', 'Synthetic Item 14', 'Synthetic Item 15', 'Synthetic Item 16']
- 风险：无自动风险
- 无法验证：AGGREGATION_MEMBERS_NOT_ENUMERATED

Direct：

The answer to the question "How many supporters of the country whose capitol is Lhasa were expected in Canberra to protest?" is 16.

Dependency候选：

FACT[r_main_0]: "Canberra" --count--> "7" [subject_type=ENTITY; object_type=NUMBER; direction=FORWARD]. FACT[r_main_1]: "7" --capital_of--> "['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6', 'Synthetic Item 7', 'Synthetic Item 8', 'Synthetic Item 9', 'Synthetic Item 10', 'Synthetic Item 11', 'Synthetic Item 12', 'Synthetic Item 13', 'Synthetic Item 14', 'Synthetic Item 15', 'Synthetic Item 16']" [subject_type=NUMBER; object_type=NUMBER; direction=FORWARD]. EXEC[agg0]: COUNT(inputs=[["Synthetic Item 1", "Synthetic Item 2", "Synthetic Item 3", "Synthetic Item 4", "Synthetic Item 5", "Synthetic Item 6", "Synthetic Item 7", "Synthetic Item 8", "Synthetic Item 9", "Synthetic Item 10", "Synthetic Item 11", "Synthetic Item 12", "Synthetic Item 13", "Synthetic Item 14", "Synthetic Item 15", "Synthetic Item 16"]]) -> "16". ANSWER: "16" [type=NUMBER].

## 10. MuSiQue / 2hop__572802_37927

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：What distinction does the city where I Knew Them formed, have in regards to size in Greece?
- Gold-blind目标：`Silver Laurel`（ENTITY）
- 矛盾：NUMBER_VALUE_TYPE_CONFLICT:Synthetic Entity 526
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "What distinction does the city where I Knew Them formed, have in regards to size in Greece?" is Silver Laurel.

Dependency候选：

FACT[r_b0_0]: "I Knew Them" --classification--> "Synthetic Entity 269" [subject_type=ENTITY; object_type=ENTITY; direction=FORWARD]. FACT[r_b0_1]: "Synthetic Entity 269" --formed_or_founded--> "Synthetic Entity 526" [subject_type=ENTITY; object_type=ENTITY; direction=FORWARD]. FACT[r_b0_2]: "Synthetic Entity 526" --numeric_attribute--> "Silver Laurel" [subject_type=ENTITY; object_type=ENTITY; direction=FORWARD]. ANSWER: "Silver Laurel" [type=ENTITY].

## 11. MuSiQue / 3hop2__11799_269681_41384

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Based only on population, where does Richard Yates' birthplace rank in the country that won the battle?
- Gold-blind目标：`Marrow Bay`（LOCATION）
- 矛盾：NUMERIC_OR_DATE_SUBJECT_FOR_ENTITY_RELATION:22
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "Based only on population, where does Richard Yates' birthplace rank in the country that won the battle?" is Marrow Bay.

Dependency候选：

FACT[r_main_0]: "Richard Yates'" --population_or_rank--> "22" [subject_type=ENTITY; object_type=NUMBER; direction=FORWARD]. FACT[r_main_1]: "22" --located_in--> "Synthetic Place 444" [subject_type=NUMBER; object_type=LOCATION; direction=FORWARD]. FACT[r_main_2]: "Synthetic Place 444" --place_of_birth--> "Marrow Bay" [subject_type=LOCATION; object_type=LOCATION; direction=FORWARD]. ANSWER: "Marrow Bay" [type=LOCATION].

## 12. MuSiQue / 3hop1__51280_6975_6923

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：How many murders were there in 2015 in the city that is the capital of the state where Wellesley College is in Mona Lisa Smile?
- Gold-blind目标：`10`（NUMBER）
- 矛盾：DECLARED_OBJECT_TYPE_VALUE_CONFLICT:['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6', 'Synthetic Item 7', 'Synthetic Item 8', 'Synthetic Item 9', 'Synthetic Item 10']
- 风险：无自动风险
- 无法验证：AGGREGATION_MEMBERS_NOT_ENUMERATED

Direct：

The answer to the question "How many murders were there in 2015 in the city that is the capital of the state where Wellesley College is in Mona Lisa Smile?" is 10.

Dependency候选：

FACT[r_main_0]: "Wellesley College" --count--> "32" [subject_type=ENTITY; object_type=NUMBER; direction=FORWARD]. FACT[r_main_1]: "32" --capital_of--> "Synthetic Place 629" [subject_type=NUMBER; object_type=LOCATION; direction=FORWARD]. FACT[r_main_2]: "Synthetic Place 629" --located_in--> "['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6', 'Synthetic Item 7', 'Synthetic Item 8', 'Synthetic Item 9', 'Synthetic Item 10']" [subject_type=LOCATION; object_type=NUMBER; direction=FORWARD]. EXEC[agg0]: COUNT(inputs=[["Synthetic Item 1", "Synthetic Item 2", "Synthetic Item 3", "Synthetic Item 4", "Synthetic Item 5", "Synthetic Item 6", "Synthetic Item 7", "Synthetic Item 8", "Synthetic Item 9", "Synthetic Item 10"]]) -> "10". ANSWER: "10" [type=NUMBER].

## 13. MuSiQue / 2hop__11167_11179

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：What is the population of the city in India the headquarters of the Northern Railway are located?
- Gold-blind目标：`Juniper Crown`（ENTITY）
- 矛盾：NUMBER_VALUE_TYPE_CONFLICT:Synthetic Place 535|DECLARED_OBJECT_TYPE_VALUE_CONFLICT:Juniper Crown
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "What is the population of the city in India the headquarters of the Northern Railway are located?" is Juniper Crown.

Dependency候选：

FACT[r_main_0]: "Northern Railway" --headquarters_location--> "Synthetic Place 535" [subject_type=ENTITY; object_type=LOCATION; direction=FORWARD]. FACT[r_main_1]: "Synthetic Place 535" --population--> "Juniper Crown" [subject_type=LOCATION; object_type=NUMBER; direction=FORWARD]. ANSWER: "Juniper Crown" [type=ENTITY].

## 14. MuSiQue / 3hop1__130679_56750_1891

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：How many meters is Riverbank State Park elevated above the largest river in the state where Hadlock Pond is located?
- Gold-blind目标：`11`（NUMBER）
- 矛盾：NUMERIC_OR_DATE_SUBJECT_FOR_ENTITY_RELATION:41|DECLARED_OBJECT_TYPE_VALUE_CONFLICT:['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6', 'Synthetic Item 7', 'Synthetic Item 8', 'Synthetic Item 9', 'Synthetic Item 10', 'Synthetic Item 11']
- 风险：无自动风险
- 无法验证：AGGREGATION_MEMBERS_NOT_ENUMERATED

Direct：

The answer to the question "How many meters is Riverbank State Park elevated above the largest river in the state where Hadlock Pond is located?" is 11.

Dependency候选：

FACT[r_main_0]: "Riverbank State Park" --count--> "41" [subject_type=ENTITY; object_type=NUMBER; direction=FORWARD]. FACT[r_main_1]: "41" --located_in--> "['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6', 'Synthetic Item 7', 'Synthetic Item 8', 'Synthetic Item 9', 'Synthetic Item 10', 'Synthetic Item 11']" [subject_type=NUMBER; object_type=NUMBER; direction=FORWARD]. EXEC[agg0]: COUNT(inputs=[["Synthetic Item 1", "Synthetic Item 2", "Synthetic Item 3", "Synthetic Item 4", "Synthetic Item 5", "Synthetic Item 6", "Synthetic Item 7", "Synthetic Item 8", "Synthetic Item 9", "Synthetic Item 10", "Synthetic Item 11"]]) -> "11". ANSWER: "11" [type=NUMBER].

## 15. MuSiQue / 2hop__11212_11226

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：In what year did the city in which the Gandhi Smriti is located first host the Asian Games?
- Gold-blind目标：`Aster Vale`（ENTITY）
- 矛盾：NUMERIC_OR_DATE_SUBJECT_FOR_ENTITY_RELATION:1243
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "In what year did the city in which the Gandhi Smriti is located first host the Asian Games?" is Aster Vale.

Dependency候选：

FACT[r_b0_0]: "Gandhi Smriti" --date--> "1243" [subject_type=ENTITY; object_type=DATE; direction=FORWARD]. FACT[r_b0_1]: "1243" --located_in--> "Aster Vale" [subject_type=DATE; object_type=ENTITY; direction=FORWARD]. ANSWER: "Aster Vale" [type=ENTITY].

## 16. MuSiQue / 2hop__584324_160917

- 自动类别：`CONFIRMED_INVALID`；链类别：`DEPENDENCY_COMPLETE`
- 问题：How many sunny days a year does the administrative territorial entity containing Berryessa experience?
- Gold-blind目标：`10`（NUMBER）
- 矛盾：NUMBER_VALUE_TYPE_CONFLICT:Berryessa|DECLARED_OBJECT_TYPE_VALUE_CONFLICT:['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6', 'Synthetic Item 7', 'Synthetic Item 8', 'Synthetic Item 9', 'Synthetic Item 10']
- 风险：无自动风险
- 无法验证：AGGREGATION_MEMBERS_NOT_ENUMERATED

Direct：

The answer to the question "How many sunny days a year does the administrative territorial entity containing Berryessa experience?" is 10.

Dependency候选：

FACT[r_main_0]: "Berryessa" --count--> "['Synthetic Item 1', 'Synthetic Item 2', 'Synthetic Item 3', 'Synthetic Item 4', 'Synthetic Item 5', 'Synthetic Item 6', 'Synthetic Item 7', 'Synthetic Item 8', 'Synthetic Item 9', 'Synthetic Item 10']" [subject_type=ENTITY; object_type=NUMBER; direction=FORWARD]. EXEC[agg0]: COUNT(inputs=[["Synthetic Item 1", "Synthetic Item 2", "Synthetic Item 3", "Synthetic Item 4", "Synthetic Item 5", "Synthetic Item 6", "Synthetic Item 7", "Synthetic Item 8", "Synthetic Item 9", "Synthetic Item 10"]]) -> "10". ANSWER: "10" [type=NUMBER].

## 17. 2WikiMultiHopQA / 6e897f380bda11eba7f7acde48001122

- 自动类别：`AUTOMATICALLY_VERIFIED_NOT_HUMAN`；链类别：`DEPENDENCY_COMPLETE`
- 问题：What is the place of birth of the director of film Daphne And The Diplomat?
- Gold-blind目标：`Lysford`（LOCATION）
- 矛盾：无自动确定矛盾
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "What is the place of birth of the director of film Daphne And The Diplomat?" is Lysford.

Dependency候选：

FACT[r_main_0]: "Daphne And The Diplomat" --director--> "Synthetic Person 762" [subject_type=ENTITY; object_type=PERSON; direction=FORWARD]. FACT[r_main_1]: "Synthetic Person 762" --place_of_birth--> "Lysford" [subject_type=PERSON; object_type=LOCATION; direction=FORWARD]. ANSWER: "Lysford" [type=LOCATION].

## 18. 2WikiMultiHopQA / 26b75b0708d511ebbd98ac1f6bf848b6

- 自动类别：`AUTOMATICALLY_VERIFIED_NOT_HUMAN`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Are François Jolivet and Ephraim Maina from the same country?
- Gold-blind目标：`no`（BOOLEAN）
- 矛盾：无自动确定矛盾
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "Are François Jolivet and Ephraim Maina from the same country?" is no.

Dependency候选：

FACT[r_b0_0]: "François Jolivet" --country--> "Synthetic Country 242" [subject_type=ENTITY; object_type=COUNTRY; direction=FORWARD]. FACT[r_b1_0]: "Ephraim Maina" --country--> "Synthetic Country 284" [subject_type=ENTITY; object_type=COUNTRY; direction=FORWARD]. EXEC[cmp0]: EQUAL(inputs=["Synthetic Country 242", "Synthetic Country 284"]) -> "no". ANSWER: "no" [type=BOOLEAN].

## 19. 2WikiMultiHopQA / 8794a65d088911ebbd6eac1f6bf848b6

- 自动类别：`AUTOMATICALLY_VERIFIED_NOT_HUMAN`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Are Lac D'Arvouin and Possum Kingdom Lake located in the same country?
- Gold-blind目标：`yes`（BOOLEAN）
- 矛盾：无自动确定矛盾
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "Are Lac D'Arvouin and Possum Kingdom Lake located in the same country?" is yes.

Dependency候选：

FACT[r_b0_0]: "Lac D'Arvouin" --location--> "Synthetic Place 466" [subject_type=ENTITY; object_type=LOCATION; direction=FORWARD]. FACT[r_b1_0]: "Possum Kingdom Lake" --location--> "Synthetic Place 466" [subject_type=ENTITY; object_type=LOCATION; direction=FORWARD]. EXEC[cmp0]: EQUAL(inputs=["Synthetic Place 466", "Synthetic Place 466"]) -> "yes". ANSWER: "yes" [type=BOOLEAN].

## 20. 2WikiMultiHopQA / e4467db8088611ebbd6dac1f6bf848b6

- 自动类别：`AUTOMATICALLY_VERIFIED_NOT_HUMAN`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Which film has the director who was born earlier, The Green Wall or The Woman That Dreamed About A Man?
- Gold-blind目标：`The Woman That Dreamed About A Man`（WORK）
- 矛盾：无自动确定矛盾
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "Which film has the director who was born earlier, The Green Wall or The Woman That Dreamed About A Man?" is The Woman That Dreamed About A Man.

Dependency候选：

FACT[r_b0_0]: "The Green Wall" --director--> "Synthetic Person 843" [subject_type=ENTITY; object_type=PERSON; direction=FORWARD]. FACT[r_b0_1]: "Synthetic Person 843" --date_of_birth--> "1977" [subject_type=PERSON; object_type=DATE; direction=FORWARD]. FACT[r_b1_0]: "The Woman That Dreamed About A Man" --director--> "Synthetic Person 728" [subject_type=ENTITY; object_type=PERSON; direction=FORWARD]. FACT[r_b1_1]: "Synthetic Person 728" --date_of_birth--> "1901" [subject_type=PERSON; object_type=DATE; direction=FORWARD]. EXEC[cmp0]: ARGMIN(inputs=[1977, 1901]) -> "The Woman That Dreamed About A Man". ANSWER: "The Woman That Dreamed About A Man" [type=WORK].

## 21. 2WikiMultiHopQA / 2965aca6086a11ebbd5fac1f6bf848b6

- 自动类别：`AUTOMATICALLY_VERIFIED_NOT_HUMAN`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Do both Bread And Tulips and Violent Shit films have the directors from the same country?
- Gold-blind目标：`yes`（BOOLEAN）
- 矛盾：无自动确定矛盾
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "Do both Bread And Tulips and Violent Shit films have the directors from the same country?" is yes.

Dependency候选：

FACT[r_b0_0]: "Bread And Tulips" --director--> "Synthetic Person 223" [subject_type=ENTITY; object_type=PERSON; direction=FORWARD]. FACT[r_b0_1]: "Synthetic Person 223" --country--> "Synthetic Country 684" [subject_type=PERSON; object_type=COUNTRY; direction=FORWARD]. FACT[r_b1_0]: "Violent Shit" --director--> "Synthetic Person 736" [subject_type=ENTITY; object_type=PERSON; direction=FORWARD]. FACT[r_b1_1]: "Synthetic Person 736" --country--> "Synthetic Country 684" [subject_type=PERSON; object_type=COUNTRY; direction=FORWARD]. EXEC[cmp0]: EQUAL(inputs=["Synthetic Country 684", "Synthetic Country 684"]) -> "yes". ANSWER: "yes" [type=BOOLEAN].

## 22. 2WikiMultiHopQA / 1b0090620bdb11eba7f7acde48001122

- 自动类别：`RISK_FLAGGED_UNVERIFIED`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Why did Christopher G. Kennedy's father die?
- Gold-blind目标：`Silver Laurel`（CAUSE）
- 矛盾：无自动确定矛盾
- 风险：RELATION_DIRECTION_OR_BINDING_UNMATCHED:r_main_0|RELATION_DIRECTION_OR_BINDING_UNMATCHED:r_main_1
- 无法验证：UNPARSED_SENTENCES|PROJECTED_VARIABLE_NOT_BOUND_FROM_TEXT

Direct：

The answer to the question "Why did Christopher G. Kennedy's father die?" is Silver Laurel.

Dependency候选：

FACT[r_main_0]: "Christopher G. Kennedy" --father--> "Synthetic Person 761" [subject_type=ENTITY; object_type=PERSON; direction=FORWARD]. FACT[r_main_1]: "Synthetic Person 761" --cause_of_death--> "Silver Laurel" [subject_type=PERSON; object_type=CAUSE; direction=FORWARD]. ANSWER: "Silver Laurel" [type=CAUSE].

## 23. 2WikiMultiHopQA / a63776100bda11eba7f7acde48001122

- 自动类别：`RISK_FLAGGED_UNVERIFIED`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Where was the place of death of Sybil B. G. Eysenck's husband?
- Gold-blind目标：`North Elwick`（LOCATION）
- 矛盾：无自动确定矛盾
- 风险：RELATION_DIRECTION_OR_BINDING_UNMATCHED:r_main_0|RELATION_DIRECTION_OR_BINDING_UNMATCHED:r_main_1
- 无法验证：UNPARSED_SENTENCES|PROJECTED_VARIABLE_NOT_BOUND_FROM_TEXT

Direct：

The answer to the question "Where was the place of death of Sybil B. G. Eysenck's husband?" is North Elwick.

Dependency候选：

FACT[r_main_0]: "Sybil B. G. Eysenck" --spouse--> "Synthetic Person 620" [subject_type=ENTITY; object_type=PERSON; direction=FORWARD]. FACT[r_main_1]: "Synthetic Person 620" --place_of_death--> "North Elwick" [subject_type=PERSON; object_type=LOCATION; direction=FORWARD]. ANSWER: "North Elwick" [type=LOCATION].

## 24. 2WikiMultiHopQA / 184221bb08f911ebbdaaac1f6bf848b6

- 自动类别：`AUTOMATICALLY_VERIFIED_NOT_HUMAN`；链类别：`DEPENDENCY_COMPLETE`
- 问题：Were both Raymond Pellegrin and Tesfay Abraha, born in the same place?
- Gold-blind目标：`no`（BOOLEAN）
- 矛盾：无自动确定矛盾
- 风险：无自动风险
- 无法验证：无

Direct：

The answer to the question "Were both Raymond Pellegrin and Tesfay Abraha, born in the same place?" is no.

Dependency候选：

FACT[r_b0_0]: "Raymond Pellegrin" --place_of_birth--> "Synthetic Place 757" [subject_type=ENTITY; object_type=LOCATION; direction=FORWARD]. FACT[r_b1_0]: "Tesfay Abraha," --place_of_birth--> "Synthetic Place 170" [subject_type=ENTITY; object_type=LOCATION; direction=FORWARD]. EXEC[cmp0]: EQUAL(inputs=["Synthetic Place 757", "Synthetic Place 170"]) -> "no". ANSWER: "no" [type=BOOLEAN].

