# Multi-Hop RAG V2 Semantic Grounding Validation综合报告

生成时间：2026-11-22T22:04:34.837608+08:00  
状态：`COMPLETE_OFFLINE_NO_API_NO_GPU_NO_PAYLOAD`

1. 继承的“1627全是不可靠”口径有91题重叠；真实互斥分区为91新增可靠代理、1536来源绑定但不可靠、316其他不可靠。1627来源绑定全集分类：{"DIRECTION_OR_SLOT_UNCLEAR": 839, "CONSTRAINT_NOT_RELATION_ONLY": 246, "AUTO_RELIABLE_PROXY_NOT_HUMAN_VERIFIED": 91, "CLEAR_RELATION_PARSER_GAP_CANDIDATE": 117, "PREDICATE_UNDETERMINED": 194, "COMPLEX_BINDING": 140}。
2. 互斥主因中的谓词问题代理共311：谓词无法确定194，明确解析器缺口候选117；不能当人工错误数。
3. 互斥主因中方向/主宾槽位不清839，复杂多引用绑定140。
4. Constraint作为互斥主因246；comparison/count/temporal/ranking/boolean的非互斥统计见`musique_constraint_analysis.csv`。
5. 1627题全部字面来源绑定，其中91为自动可靠代理、1536被可靠性门拒绝；实际语义支持仍待人工审核，不能称为来源充分。
6. MuSiQue 200题按纠正后的互斥分区严格40/40/80/40分层，覆盖2/3/4跳和多种答案类型；组件重复情况见manifest。
7. Hotpot确定性证据保留原分类：21疑似OpenIE漏抽取、4可能方向问题、25同句绑定失败、46来源绑定关系观察、24复杂Comparison；语义真实性仍需人工审核。
8. Evidence-only恢复清晰关系代理48/320、可见来源关系代理26/320，但完整多跳接纳为0/320；“正确恢复”数量不可估计。
9. Oracle自动可靠代理126/320，与Evidence-only完整接纳差126；两者权限不可混淆。
10. Oracle统一审核集上V1结构127/320，V2 Relation结构287/320；Evidence-only下V1因依赖隐藏标注标为NOT_APPLICABLE，而非0性能，V2虽输出320/320模板但完整接纳0/320。
11. Bind在Oracle图中保留跨跳引用；Evidence-only原型无法验证隐式Bind改善，当前无独立增益证据。
12. Constraint能显式保留提示，但正确率不可估计。
13. Source门在48个清晰关系代理中减少22个无充分可见来源代理，保留26个；错误减少量不可估计。
14. 放宽规则产生大量低置信模板，Full Admission主动拒绝，是否错误绑定仍待人工标注。
15. Relation Precision、Direction/Binding/Constraint Accuracy、Source Precision、False Admission均为NOT_ESTIMABLE_PENDING_REVIEW。
16. V2实际增加统一序列化、显式算子、来源追踪、权限隔离和主动拒绝能力。
17. 规则扩展、QID/分母修复和Schema工程化不是独立算法贡献。
18. 已具备构建与审核统一方法的工程基础，尚无准确率优势证据。
19. 未验证：Bind准确性、Constraint语义、Source Precision、Precision-Coverage优势及跨数据集泛化。
20. 下一阶段优先对冻结200+120队列进行独立人工双审，再在已冻结的新train来源隔离清单上盲测Evidence-only结构。

独立测试清单已冻结400题，本轮未运行其结构或任何攻击评价。
