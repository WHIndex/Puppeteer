# Unified Query Parser V2

V2保留统一Typed Logical Query IR，只在Question-only表面可见关系语义明确时创建Synthetic Bridge Slot。它不恢复真实Gold中间实体，也不读取QID、答案、Supporting Facts、原生类型或官方分解。

核心改动：通用关系构式规范化；相对从句依赖计数；比较候选双分支；多约束Join；3/4跳不降跳；无法辨认谓词继续UNSUPPORTED。

固定900同题结果：

|数据集|V1完整|V2完整|V1依赖正确|V2依赖正确|改善|退化|
|---|---:|---:|---:|---:|---:|---:|
|2WikiMultiHopQA|267|288|233|216|15|32|
|HotpotQA|97|214|20|76|61|5|
|MuSiQue|138|245|31|64|40|7|

这些是固定900上的重复开发结果，不是新独立泛化。关系语义匹配对Hotpot原生标注不可得，不能以步数匹配代替关系正确。
