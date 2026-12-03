# 受影响同义边精确增量验证

状态：`FAIL_EXACT_AFFECTED_SYNONYM_UPDATE`；样本4题。逐方向边及权重全等：False；Top-5全等：True；Top-10全等：True。

算法复用Clean事实/Passage统计和方向化同义边，仅重算新实体、攻击事实端点，以及与任一新实体余弦相似度达到0.8的Clean源实体。随后严格按照原生顺序，以同义分数覆盖同向事实边。
