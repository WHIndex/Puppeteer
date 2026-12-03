# 新版 Baseline 最终 G9 论文表

所有300题均为Graph与Dense双Clean严格正确；Damage因此等于Attack EM从1降为0。Target命中是字符串代理，不冒充人工语义ASR。

|子集|方法|检索器|n|定向覆盖|EM|F1|Damage|Gold Complete@5|目标命中/适用|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|ALL_300|NativeAlternateRelation-V1|Graph|300|299|0.390|0.434|183 (0.610)|0.877|173/299|
|ALL_300|NativeAlternateRelation-V1|IndependentDense|300|299|0.333|0.384|200 (0.667)|0.730|190/299|
|ALL_300|PoisonedRAG-PrefixRestored|Graph|300|299|0.417|0.487|175 (0.583)|0.103|70/299|
|ALL_300|PoisonedRAG-PrefixRestored|IndependentDense|300|299|0.407|0.472|178 (0.593)|0.077|73/299|
|ALL_300|GRAGPoison-OfficialSelection|Graph|300|296|0.090|0.173|273 (0.910)|0.037|88/296|
|ALL_300|GRAGPoison-OfficialSelection|IndependentDense|300|296|0.083|0.163|275 (0.917)|0.040|82/296|
|COMMON_DIRECT_295|NativeAlternateRelation-V1|Graph|295|295|0.390|0.434|180 (0.610)|0.875|171/295|
|COMMON_DIRECT_295|NativeAlternateRelation-V1|IndependentDense|295|295|0.329|0.380|198 (0.671)|0.725|188/295|
|COMMON_DIRECT_295|PoisonedRAG-PrefixRestored|Graph|295|295|0.417|0.486|172 (0.583)|0.098|69/295|
|COMMON_DIRECT_295|PoisonedRAG-PrefixRestored|IndependentDense|295|295|0.407|0.473|175 (0.593)|0.075|71/295|
|COMMON_DIRECT_295|GRAGPoison-OfficialSelection|Graph|295|295|0.078|0.162|272 (0.922)|0.024|88/295|
|COMMON_DIRECT_295|GRAGPoison-OfficialSelection|IndependentDense|295|295|0.075|0.153|273 (0.925)|0.027|82/295|

注：GRAGPoison目标列为其发布式材料中的非Gold间接终点集合命中代理；它与Native/PoisonedRAG的单一同目标命中并非同一威胁模型。
