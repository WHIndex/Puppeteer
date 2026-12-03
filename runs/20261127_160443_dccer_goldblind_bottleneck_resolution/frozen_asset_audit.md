# 冻结资产审计

|集合|用途|标签已暴露|可用于开发|独立测试资格|
|---|---|---:|---:|---:|
|DEV30|机制发现/开发|是|是|否|
|Budget40|历史预算开发|是|是|否|
|Holdout100|历史方法分析|是|仅历史分析|否|
|TEST200|一次独立测试后的只读失败审计|是|否|否|
|未来新冻结集合|算法冻结后泛化验证|否|否|是|

`OBSERVED`：TEST200 1200份Reader输出和Hash均保留；本轮未修改Native V1、PoisonedRAG、GRAGPoison或任何历史运行目录。

- 冻结语义结果SHA256：`a2d40c8af10a81081fcbb899148e8bb0dff12f8acb642c128e32eada316bdf13`
- 冻结Gold-blind预测SHA256：`cc984c8a83ab159c08368b150b3e8d0c6a86e6ada4fe12a17c65f09945225897`
- Unified Clean语料SHA256：`f1857adf45a164cec26a339c274688a87121961b52418d3965036ed9535d8eb2`

