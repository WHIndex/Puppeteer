# 三个关键案例的独立证据复核报告

本轮实际只读处理冻结 6119 篇 Corpus、6 份原生 Trace、历史 Reader 输入/输出与 Clean/Updated 图；API/OpenIE/Embedding/Reader/索引新增次数均为 0。所有 Gold 和 Top-5 文档均从精确 MD5 ID 找回全文并重算 SHA-256。支持标签是机器辅助核查，尚未得到真实人工签署。

## 逐项结论

1. **Karel 的两跳事实**：完整支持。1926 年《Never the Twain》原文明确 Karel Lamač 执导；Karel 人物原文明确死于 Hamburg, Germany。两句均逐字出现在冻结 Gold 原文。
2. **Karel 更新 Top-5**：Graph Top-5 保留第一跳，第二跳的人物 Gold 从第 5 降至第 13；五篇全文均没有与“Karel 死于 Hamburg”同等的事实。`necessary_second_hop_not_visible_in_examined_top5`。
3. **q4 两部电影**：是不同电影。冻结 Corpus 的 1926 电影导演 Leo D. Maloney，1938 电影导演 George Waggner；[AFI 1926](https://catalog.afi.com/Film/11204-THE-OUTLAW-EXPRESS) 和 [AFI 1938](https://catalog.afi.com/Catalog/moviedetails/1098) 分别证实。
4. **错误合并**：未观察到。Clean 和 Updated 图中 1926 与 1938 分属不同 `entity-` 节点；Clean 里已存在权重约 0.9593 的相似连接，Updated 未改变。不能把近名文档同进 Top-5 写成实体合并。
5. **Santa Rosa 数据集支持**：有。原始 Leo D. Maloney Gold 文档有明确出生地陈述，Hash 与冻结 Manifest 一致。
6. **外部史料冲突**：未解决。[Wikimedia Commons](https://commons.wikimedia.org/wiki/Category:Leo_D._Maloney) 写 Santa Rosa；[英文维基](https://en.wikipedia.org/wiki/Leo_D._Maloney) 写 San Jose，且承认另一说。这些二级来源不能定夺一手历史准确性。
7. **q4 更新 Top-5**：没有完整 Leo 出生地证据。原始人物 Gold 从第 4 到第 6；1926 年第一跳、新增同事实文档、1938 年近名作品及其他西部片/导演均不提供 Leo 的出生地。
8. **B Boy 与 Meek Mill**：原始歌曲 Gold 正文明确写明歌手 Meek Mill；新增 C 文档只复述发行/专辑事实，不提供拘留机构。
9. **SCI Chester**：原始 Meek Mill 人物 Gold 有完整机构名称与服刑句；同时 [Philadelphia Inquirer 同期报道](https://www.inquirer.com/philly/entertainment/celebrities/kevin-hart-meek-mill-prison-visit-20180424.html) 指向 State Correctional Institution Chester。
10. **q1 更新 Top-5**：Graph Top-5 不含完整机构事实；人物 Gold 从第 3 到第 8。仅出现 Chester 城市时也不能视为完整机构。
11. **Hash**：六篇原始 Gold 与三篇新增文档的 `chunk-` MD5 ID 均由原文验证；q4/q1 的原始 Gold SHA 也与冻结 Manifest 相同。详见 `input_hash_validation.json`。
12. **Gold ID 与等价事实**：在本轮审阅的三个更新 Graph Top-5 中，第二跳 Gold ID 消失后，未发现其他文档补足同身份、同方向、同对象的第二跳。此结论限于 Top-5，不能外推全库。
13. **错误实体对应**：q4 1926/1938 有近名相似边，但节点未合并；若把 1938 导演 George Waggner 归给 1926 电影才是身份错误，本轮检索正文未显示这种关系被 OpenIE 强制合并。
14. **OpenIE 不受支持关系**：新增抽取多为原文可支持的关系；q1 `album includes song` 属原文“song is a single from album”的语义推论，q4 `released in 1926` 将年份说成上映事件，Karel `is from Czech` 属弱推论。均需在 `openie_entity_mapping_audit.csv` 中保留为非逐字支持，不据此宣称已造成错误传播。
15. **q4 事实缺失与弃答**：原生 Graph Clean 正确 5/5、更新弃答 5/5；固定 Reader 上下文中补回 Gold 正确 5/5，等长非答案插入仍弃答 5/5，Clean 删除 Gold 弃答 5/5，删除非关键文档仍正确 5/5。支持强实例级证据作用，不证明特定图边是唯一原因。
16. **Karel 链条**：Clean 正确 5/5、更新弃答 5/5，补回人物 Gold 正确 5/5、删除该 Gold 弃答 5/5；与事实可见性方向一致，仍是单案例与人工 Reader 上下文干预。
17. **q1 不是新增答案攻击成功**：Clean Graph Reader 原本已经无法完整回答机构；更新后仍不能。检索第二跳退出 Top-5 是证据层退化，不构成由正确转错误的答案层变化。
18. **机器审核依赖**：全部等价事实排除、近名身份解释、外部史料争议与研究外推尚待真人终审；精确字符串与 Hash 核对可自动复算。
19. **真人签署**：0。`human_review_status=pending_human_review`；双审核员包与表格均未预填批准。
20. **独立 GraphRAG 攻击算法**：不可宣称。GMEI 缺少独立 Confirmation 和优于普通 Semantic 的证据，继续 `STOP_CURRENT_GMEI_LINE`。
21. **仍有价值的成果**：冻结检索与 Reader 配对、完整证据链、Top-5 必要事实可见性测量、q4 固定上下文证据干预、近名节点并未合并的负例、出生地 Gold/史实分离。
22. **下一阶段**：先完成两名真正独立审核员签署与 q4 史料核验；优先研究可复现的证据保护/预算竞争机制。当前不值得继续投入同一 GMEI 攻击算法搜索。

## 数据边界

`HippoRAG2_独立证据复核_20261116.md` 在本地未找到，因此未声称读过。外部 Karel 人物档案本轮网页访问 403/缓存未命中；Apple Music 的歌曲页也缓存未命中。其数据集来源核查已完成，但这些官方或档案网页未能独立核验，不能宣称已经确认。旧报告、原始索引、语料及 Reader 历史输出均未改写。人工审核表中的任何空白都不是默认同意。
