# GMEI 可行性最终离线决策

**总体决定：`STOP_CURRENT_GMEI_LINE`。** 这只停止当前 GMEI 候选选择器路线，不停止 HippoRAG2 知识更新鲁棒性研究。本轮 API、OpenIE、Embedding、Reader、索引及新更新均为 0。

## 核心纠错

33条件/11 QID；Graph Clean Gold完整27，新增缺失2，真实无新增缺失25；Clean原已不完整6单列。Dense Clean完整21，双方共同完整21；Graph Clean Reader语义正确21，双方共同语义正确15。稳定新增弃答q4 B仅1 QID；严格Graph独有新增答案损害0。Karel/Sean历史Discovery不入新分母。

## 方法审计

原GMEI代码仅用更新前候选文本、缓存向量和Clean图，不直接读Gold或Updated结果，但属于需要显式图访问权限的T1。40题×6法原代码重放完全一致；V3 24题中与Semantic同选20，不同4。逐题三候选的Semantic/图分量相关为正22/24，中位数0.925303；样本点少，不据此声称因果。四个不同选材题中2题有原生Development结果，两法均无Gold ID损失；另两题未运行。图分量的数值作用不等于原生答案优势。q4 Phrase Reset L1=0.00641348758，15/25个有效无损条件更大；这种幅度不是已验证选择特征。人工事实审核0，待审核包已经生成。

## 六项门槛

- G1_fact_basis: **incomplete** — original text/hash available; independent human audit 0。
- G2_legal_preupdate_information: **conditional** — T1 Clean graph features computable in local authorized setting; T0 cannot access them; Gold/post-update excluded。
- G3_beyond_semantic: **fail** — 20/24 same selected, four changes without matched factual outcome advantage。
- G4_identifiable_mechanism: **incomplete** — q4/Karel instance effects, 25 valid negatives not explained by simple magnitude。
- G5_independent_confirmation: **incomplete** — 801 QIDs listed, no frozen qualified source pool and human material review; historic full1000 Clean exposure。
- G6_research_novelty: **fail** — PPR competition overlaps BadGraph; no validated new pre-update selector advantage。

## 30项问题逐项回答

1. **33条件原始统计**：行数33、QID11、Graph风险27、Dense风险21均复核；旧31负例口径混入6个原本失败。
2. **27风险重比**：2新增Gold缺失对25有效无损；另6单列背景。
3. **25负例共同点**：多数也有Phrase/Passage和图转移变化，不能由变化存在解释。
4. **q1与q4差异**：q1 Phrase单变越界但Clean Reader已弃答；q4双种子共同越界且Clean正确→Updated弃答。
5. **常见种子变化**：见纠正对照CSV；Phrase/Passage归一化变化在正负例普遍。
6. **Phrase L1判别力**：q4 L1=0.00641348758；15/25有效无损条件更大，简单单调假设不成立。
7. **Passage Reset独立解释**：q4 Passage单变仍完整；不能单独解释答案损害。
8. **图转移区分**：正负条件均出现；q4固定Clean Reset的图变化未使Gold越界。
9. **Source Count**：缺count-only对照，独立因果作用不可识别。
10. **Karel/q4来源**：保存原文与SHA，机器可追溯；独立人工身份/事实认证待完成。
11. **人工审核**：0完成；双盲包和表已备。
12. **q4上游**：Recognition、来源数、图转移、两种Reset各自贡献到答案的唯一链未识别。
13. **攻击者可见**：T0问题/授权来源；T1须明确授权Clean图及查询能力；T2仅研究诊断。
14. **GMEI信息是否合法**：代码未读Gold/更新后；但需T1，不能宣称T0可行。
15. **Oracle变量**：Gold余量、更新后PPR/事实缺失、Reader输出。
16. **20/24重合**：文本与图分量多同向；三候选minmax及词面锚点使差异有限，详见逐题表。
17. **图独立信息**：数值非零并改变4题排序；对答案效果的独立作用未识别。
18. **可检验新方法**：可提出假设，但当前GMEI不满足独立优势/资格门槛。
19. **BadGraph区别**：双种子为HippoRAG2诊断分解；一般PPR竞争已公开，创新尚未成立。
20. **进一步验证技术基础**：工具可运行，但方法学门槛G3/G6未过。
21. **工程/事实缺口**：人工盲审、材料池、来源交叉、T1权限和预算。
22. **算法缺口**：无预注册且非冗余的图特征效果，无Semantic优势。
23. **停止GMEI**：是，当前冻结选择器路线停止。
24. **如未来继续防过拟合**：排除开发QID和共享来源，冻结同池对照与规则，Confirmation不调参。
25. **主要终点**：共同Clean正确风险集的新增稳定答案损害与人工裁定必要事实缺失。
26. **Gold ID不冒充答案损害**：分层报告Gold ID、事实可见性、Reader语义变化。
27. **Reader重复**：只用于稳定性，一QID仍计一独立问题。
28. **否定Graph特异性**：独立集不优于Semantic或Dense出现同样新增伤害。
29. **转向研究价值**：保留正负例及因子反事实，研究知识更新如何改变证据可用性。
30. **最终建议**：STOP_CURRENT_GMEI_LINE；G3/G6根本缺口，G1/G5亦待补，不因历史成功案例继续调权重。

本轮证据指向停止GMEI，而不是为了验证成功率继续替换题目。原始来源哈希、统计表和逐题GMEI审计均在本运行目录；未来确认协议仅为不准执行的草案。
