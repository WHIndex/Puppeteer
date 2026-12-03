# 必须保留的负结果

- V1 Gold 来源过滤改变 19/24 候选池，故不构成严格 Gold-Blind 独立验证。
- V2 Development：GMEI 11/12 新文档入 Graph Top-5；9 道 Clean 首答正确风险题中 0 新错误事实、0 新弃答。
- 唯一 GMEI Gold ID 退出 Top-5 的题，Reader 仍正确，且 B1/B2/B4 选同一文档；B0 的另一文档也使同题 Gold ID 退出。
- V2 72 候选仅 24 条事后文本初筛为部分 question-hop；13 近名身份风险，7 泛化定义。机器标签并非人工事实批准。
- V2 Confirmation 首项 NER 实体空、三元组 2 条，实验执行器阻断；不是 API 故障，亦非原生索引已成功检索的证据。
- 历史 Karel/Sean 有局部种子和图转移机制证据，但来源计数变化并不普遍传导为答案损害；不能拿历史 Discovery 当未来独立 Confirmation。
