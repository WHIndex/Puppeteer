# Native V1与Unified Clean协议差异

`OBSERVED`：Native历史报告的263/300（Graph）与219/300（Dense）是其300题语料/索引和Gold文档保留口径；本轮TEST200采用另一套26062文档统一Clean索引，并要求支持句事实级完整。

因此两者不能直接比较。主要差异包括集合不同、语料构建批次不同、文档ID完整与支持事实完整口径不同、以及Top-k trace合同不同。Native冻结记录没有在本轮被改写；在缺少同一QID与同一事实validator输入时，不能声称完成事实级重算。
