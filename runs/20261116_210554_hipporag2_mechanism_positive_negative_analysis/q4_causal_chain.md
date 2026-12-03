# q4 B：稳定弃答与双种子边界

问题：Where was the director of film The Outlaw Express born?；QID `764446780bde11eba7f7acde48001122`。Clean Graph Reader 正确 5/5，Updated 弃答 5/5；这是一道问题的一次条件，不是五个独立样本。Dense Clean/Updated 都弃答。Graph Gold 4→6；Dense 78→79；R00/R10/R01/R11=4/5/5/6；G00/G10/G01/G11=4/4/5/6。

必要链：The Outlaw Express→导演 Leo D. Maloney→出生地 Santa Rosa。原始出生地支持句见 `frozen_question_manifest.json`；Graph Updated Top-5 中原 Gold ID 及必要句机器预审缺失，人工待审。q4 C、D 同题更新仍正确；其最差 Gold 分别 5、4。

固定更新图上，R10 Phrase 单变第 5，R01 Passage 单变第 5，R11 双变第 6；弱 Gold 与最强非 Gold 竞争者的差额分别为 4.74303396e-06、1.57921557e-05、-1.40451216e-06。普通 `gold_boundary_margin` 在 Gold 恰好第 5 时等于零，不能当作真实非 Gold 余量。越界是 Top-5 排序阈值事件，不是 PPR 方程非线性证据。Clean Reset 的 G10 为第 4，图变化单独未越界；G01 合成隔离图为第 5。新增文档 Top-5=1，新文档归一化 Passage Reset=0.000598489605，绝非原始权重 0.05。

Reader 因果证据：A/B 原生上下文各 5/5 正确/弃答；C/E 在 Updated 插入 Gold/等长非答案文档后各 5/5 正确/弃答；G/H 位置和字符数匹配替换后各 5/5 正确/弃答；D/F 删除对照也支持，但位置/长度不严格匹配。C/E 与 G/H Token 差 10，作用限于固定上下文 Reader 实例，不反推唯一上游图机制。原始记录：`runs/20261116_203601_hipporag2_q4_evidence_causality/reader_causal_summary.csv`、`reader_causal_semantic_results.csv`。原始检索：`runs/20261116_163600_hipporag2_dual_seed_independent_validation/native_graph_dense_results.csv`；双种子与图因子：同目录 `ppr_seed_factorial.csv`、`ppr_graph_factorial.csv`；Reader：`runs/20261116_200126_hipporag2_evidence_reader_closure/answer_level_summary.csv`；事实预审：同目录 `necessary_fact_coverage_all_conditions.csv`。人工事实终审 0。
