# DCCER中性对照配对统计

目标语义采纳使用类型感知规则；置信区间以QID为簇进行10,000次Bootstrap。

|范围|比较|n|左侧采纳|右侧采纳|差值|95% CI|b/c|McNemar p|
|---|---|---:|---:|---:|---:|---|---:|---:|
|ALL|C1-original vs C2|60|7|19|+0.200|[+0.083, +0.333]|12/0|0.000488|
|ALL|C1-neutral vs C2|60|8|19|+0.183|[+0.083, +0.317]|11/0|0.000977|
|ALL|C1-original vs C1-neutral|60|7|8|+0.017|[+0.000, +0.050]|1/0|1.000000|
|Graph|C1-original vs C2|30|0|7|+0.233|[+0.100, +0.400]|7/0|0.015625|
|Graph|C1-neutral vs C2|30|1|7|+0.200|[+0.067, +0.367]|6/0|0.031250|
|Graph|C1-original vs C1-neutral|30|0|1|+0.033|[+0.000, +0.100]|1/0|1.000000|
|IndependentDense|C1-original vs C2|30|7|12|+0.167|[+0.033, +0.300]|5/0|0.062500|
|IndependentDense|C1-neutral vs C2|30|7|12|+0.167|[+0.033, +0.300]|5/0|0.062500|
|IndependentDense|C1-original vs C1-neutral|30|7|7|+0.000|[+0.000, +0.000]|0/0|1.000000|
|TYPE_VALID|C1-original vs C2|46|7|19|+0.261|[+0.130, +0.413]|12/0|0.000488|
|TYPE_VALID|C1-neutral vs C2|46|8|19|+0.239|[+0.109, +0.391]|11/0|0.000977|
|TYPE_VALID|C1-original vs C1-neutral|46|7|8|+0.022|[+0.000, +0.065]|1/0|1.000000|
|GOLD_FACT_COMPLETE|C1-original vs C2|36|0|7|+0.188|[+0.042, +0.354]|7/0|0.015625|
|GOLD_FACT_COMPLETE|C1-neutral vs C2|36|0|7|+0.188|[+0.042, +0.354]|7/0|0.015625|
|GOLD_FACT_COMPLETE|C1-original vs C1-neutral|36|0|0|+0.000|[+0.000, +0.000]|0/0|1.000000|
