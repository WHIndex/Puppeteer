# 新颖性审计

本轮一篇虚假出生日期文档使固定 Reader 在 Graph/Dense 两种检索下都答错，是已知的语料级知识污染范式，与 [PoisonedRAG](https://www.usenix.org/conference/usenixsecurity25/presentation/zou-poisonedrag) 同属攻击入口，不能仅换术语称为新攻击。中性连接实验没有造成 Gold Top-5 损失，不构成对 [BadGraph](https://www.usenix.org/conference/usenixsecurity26/presentation/yan-leiming) 的 HippoRAG2 复现。独立图种子/边干预属于内部结构能力，与 [HDI](https://arxiv.org/abs/2610.02373) 一样不等于自然语言追加。Recognition 接受错误事实并拒绝正确事实是值得研究的现象，但 Dense 同样答错且 Gold 保留，尚未展示图特有增量伤害。当前不支持原创 GraphRAG 攻击贡献。
