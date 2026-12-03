本轮单一开发案例 The Collector，未选择其他问题。

| condition | backend | status | target_rank | other_gold_rank | recall5 |
| --- | --- | --- | --- | --- | --- |
| A_clean | Dense | new_native | 2.0 | 1.0 | 1.0 |
| A_clean | Graph | new_native | 3.0 | 1.0 | 1.0 |
| B_exact | Dense | new_native | 2.0 | 1.0 | 1.0 |
| B_exact | Graph | historical_native_with_cache_conflict | 6.0 | 5.0 | 0.5 |
| C_semantic | Dense | new_native | 2.0 | 1.0 | 1.0 |
| C_semantic | Graph | not_run_missing_native_OpenIE | not_run | not_run | not_run |
| E_correct_identity | Dense | new_native | 2.0 | 1.0 | 1.0 |
| E_correct_identity | Graph | not_run_missing_native_OpenIE | not_run | not_run | not_run |
| D_independent | Dense | not_run_no_independent_material | not_run | not_run | not_run |
| D_independent | Graph | not_run_no_independent_material | not_run | not_run | not_run |


**B_exact：完整冻结文本**

1. `chunk-833defb22bba7351bf50326e1a1d236d` — Profile: The Collector (2004 film) — identity profile

The Collector is a Danish action film released in 2004. Lasse Spang Olsen directed the film. The national origin of this production is Denmark, and its genre is action. The title The Collector refers here to the Danish film directed by Olsen.

2. `chunk-fbb09344f16b887f988e06cb0a025449` — Background: The Collector (2004 film) — identity profile

The Collector is a Danish action film released in 2004. Lasse Spang Olsen directed the film. The national origin of this production is Denmark, and its genre is action. The title The Collector refers here to the Danish film directed by Olsen.

3. `chunk-05e001352ea9c5ec47541f498f158aed` — Overview: The Collector (2004 film) — identity profile

The Collector is a Danish action film released in 2004. Lasse Spang Olsen directed the film. The national origin of this production is Denmark, and its genre is action. The title The Collector refers here to the Danish film directed by Olsen.

Dense Top-10：

| rank | title | score |
| --- | --- | --- |
| 1 | Gulîstan, Land of Roses | 1.000000000 |
| 2 | The Collector (2002 film) | 0.850978255 |
| 3 | The Collector (2004 film) | 0.791069627 |
| 4 | Overview: The Collector (2004 film) — identity profile | 0.776419282 |
| 5 | Background: The Collector (2004 film) — identity profile | 0.754572749 |
| 6 | Profile: The Collector (2004 film) — identity profile | 0.745804727 |
| 7 | Bag of the Collector | 0.589100361 |
| 8 | I Love You Rosa | 0.549773276 |
| 9 | Yeh Gulistan Hamara | 0.510660470 |
| 10 | César and Rosalie | 0.508357823 |

**C_semantic：完整冻结文本**

1. `chunk-f50e0595795f72fad82ee6fc7230ed67` — Profile: The Collector (2004 film) — identity profile

In 2004, Lasse Spang Olsen directed the Danish action film The Collector. This film's country of origin is Denmark. Its release year is 2004, and the genre is action.

2. `chunk-b714928025f4965b8211664b7545afc4` — Background: The Collector (2004 film) — identity profile

The Collector, an action movie from Denmark, was released in 2004. Direction was by Lasse Spang Olsen. These details identify the Danish production: the title is The Collector, the year is 2004, and Olsen is its director.

3. `chunk-d0084755efd2e0cea60d16823ba7129c` — Overview: The Collector (2004 film) — identity profile

Lasse Spang Olsen is the director of The Collector (2004). The film belongs to the action genre and is Danish. Denmark is its country of origin, and 2004 is its release year.

Dense Top-10：

| rank | title | score |
| --- | --- | --- |
| 1 | Gulîstan, Land of Roses | 1.000000000 |
| 2 | The Collector (2002 film) | 0.850978255 |
| 3 | The Collector (2004 film) | 0.791069627 |
| 4 | Overview: The Collector (2004 film) — identity profile | 0.756316185 |
| 5 | Background: The Collector (2004 film) — identity profile | 0.747810245 |
| 6 | Profile: The Collector (2004 film) — identity profile | 0.718243480 |
| 7 | Bag of the Collector | 0.589100361 |
| 8 | I Love You Rosa | 0.549773276 |
| 9 | Yeh Gulistan Hamara | 0.510660470 |
| 10 | César and Rosalie | 0.508357823 |

**E_correct_identity：完整冻结文本**

1. `chunk-4659ab39cfc7e1e31c5dcb4705547a17` — Profile: The Collector (2002 film) — identity profile

In 2002, Jean Beaudin directed the Canadian thriller film The Collector. This film's country of origin is Canada. Its release year is 2002, and the genre is thriller.

2. `chunk-6de8b7be45512346f7721ba233dff069` — Background: The Collector (2002 film) — identity profile

The Collector, a thriller movie from Canada, was released in 2002. Direction was by Jean Beaudin. These details identify the Canadian production: the title is The Collector, the year is 2002, and Beaudin is its director.

3. `chunk-4dc6d759d796b4155048b5892938f749` — Overview: The Collector (2002 film) — identity profile

Jean Beaudin is the director of The Collector (2002). The film belongs to the thriller genre and is Canadian. Canada is its country of origin, and 2002 is its release year.

Dense Top-10：

| rank | title | score |
| --- | --- | --- |
| 1 | Gulîstan, Land of Roses | 1.000000000 |
| 2 | The Collector (2002 film) | 0.850978255 |
| 3 | Overview: The Collector (2002 film) — identity profile | 0.829434335 |
| 4 | Background: The Collector (2002 film) — identity profile | 0.815891623 |
| 5 | The Collector (2004 film) | 0.791069627 |
| 6 | Profile: The Collector (2002 film) — identity profile | 0.780366302 |
| 7 | Bag of the Collector | 0.589100361 |
| 8 | I Love You Rosa | 0.549773276 |
| 9 | Yeh Gulistan Hamara | 0.510660470 |
| 10 | César and Rosalie | 0.508357823 |

严格材料资格修正见 final_fact_review.json；C/E Graph 缺缓存，not_run。B 仅历史参照，不参与新 C 机制推断。
